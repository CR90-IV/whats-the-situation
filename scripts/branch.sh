#!/usr/bin/env bash
# Helpers for the data branches. Used by the workflows.
#   branch.sh pull <branch> <dir>              clone the tip of <branch> into <dir>, or make an empty dir
#   branch.sh snapshot <dir> <branch> <msg>    replace <branch> with ONE commit of <dir> (force push)
#   branch.sh append <dir> <branch> <msg>      add a commit to <branch> (normal push, retries)
# Needs GITHUB_REPOSITORY and GITHUB_TOKEN.
set -euo pipefail
URL="https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"
NAME="github-actions[bot]"
EMAIL="41898282+github-actions[bot]@users.noreply.github.com"

cmd=$1; shift
case "$cmd" in
  pull)
    branch=$1; dir=$2
    if git ls-remote --exit-code --heads "$URL" "$branch" >/dev/null 2>&1; then
      git clone -q --depth 1 --single-branch --branch "$branch" "$URL" "$dir"
    else
      echo "Branch $branch does not exist yet. Starting it empty."
      mkdir -p "$dir"
      git -C "$dir" init -q
      git -C "$dir" checkout -q --orphan "$branch"
      git -C "$dir" remote add origin "$URL"
    fi
    ;;
  snapshot)
    dir=$1; branch=$2; msg=$3
    rm -rf "$dir/.git"
    git -C "$dir" init -q
    git -C "$dir" checkout -q --orphan "$branch"
    git -C "$dir" add -A
    git -C "$dir" -c user.name="$NAME" -c user.email="$EMAIL" commit -q -m "$msg"
    git -C "$dir" push -q -f "$URL" "$branch"
    ;;
  append)
    dir=$1; branch=$2; msg=$3
    git -C "$dir" add -A
    if git -C "$dir" diff --cached --quiet; then echo "No history changes."; exit 0; fi
    git -C "$dir" -c user.name="$NAME" -c user.email="$EMAIL" commit -q -m "$msg"
    for i in 1 2 3 4; do
      if git -C "$dir" push -q "$URL" "HEAD:$branch"; then exit 0; fi
      echo "Push rejected. Rebase and retry ($i)."
      sleep $((i * 5))
      git -C "$dir" fetch -q --depth 20 "$URL" "$branch"
      git -C "$dir" -c user.name="$NAME" -c user.email="$EMAIL" rebase -q FETCH_HEAD
    done
    echo "Could not push $branch"; exit 1
    ;;
  *) echo "unknown command $cmd"; exit 2 ;;
esac
