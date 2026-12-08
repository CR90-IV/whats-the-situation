#!/usr/bin/env bash
# Collection loop for one long `collect` run. GitHub's scheduler starts runs late or drops them, so one run
# collects every 15 minutes (at :04, :19, :34 and :49) for LOOP_MINUTES and then starts the next run with
# workflow_dispatch. (A GITHUB_TOKEN can start workflow_dispatch runs; other events it causes start nothing.)
#
# Between slots the job only sleeps. Each slot: run the pipeline, push both data branches, start deploy-site.
# The loop stops early, and starts no next run, when a backfill run waits: backfill starts collect again
# when it ends. Needs GITHUB_TOKEN, GH_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID and REF.
#   collect_loop.sh <loop-minutes> [pipeline args for the first slot...]
set -uo pipefail
LOOP_MINUTES=${1:-340}; shift || true
FIRST_ARGS=("$@")
REPO_API="repos/${GITHUB_REPOSITORY}/actions/workflows"
START=$(date -u +%s)
END=$((START + LOOP_MINUTES * 60))
OFFSET=240 # 4 minutes past each quarter hour

slot() {
  local args=("$@")
  echo "::group::Slot $(date -u +%H:%M)"
  uv run python -m pipeline.run --data _data --history _history "${args[@]}" || echo "::warning::pipeline.run failed"
  scripts/branch.sh append _history history "Collect ${GITHUB_RUN_ID} $(date -u +%H:%M)" || echo "::warning::history push failed; retry next slot"
  scripts/branch.sh snapshot _data data "Snapshot ${GITHUB_RUN_ID} $(date -u +%H:%M)" || echo "::warning::data push failed; retry next slot"
  gh api -X POST "${REPO_API}/deploy-site.yml/dispatches" -f ref="${REF}" >/dev/null || echo "::warning::could not start deploy-site"
  echo "::endgroup::"
}

backfill_waiting() {
  local n
  n=$(gh api "${REPO_API}/backfill.yml/runs?per_page=5" \
      --jq '[.workflow_runs[] | select(.status == "queued" or .status == "pending" or .status == "waiting")] | length' 2>/dev/null)
  [ "${n:-0}" -gt 0 ]
}

slot "${FIRST_ARGS[@]}"
while :; do
  now=$(date -u +%s)
  next=$(( ((now - OFFSET) / 900 + 1) * 900 + OFFSET ))
  if [ "$next" -ge "$END" ]; then break; fi
  if backfill_waiting; then
    echo "A backfill run is waiting. Stop here; backfill starts collect again when it ends."
    exit 0
  fi
  sleep $((next - now))
  slot
done

echo "Loop time used. Start the next collect run."
gh api -X POST "${REPO_API}/collect.yml/dispatches" -f ref="${REF}" || { echo "::error::could not start the next run"; exit 1; }
