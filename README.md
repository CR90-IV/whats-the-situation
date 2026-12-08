# What’s the situation?

A dashboard for Great Britain.

A personal dashboard that shows the live condition of critical systems in Great Britain (England, Scotland, Wales): electricity, gas, water (floods), weather, rail, fuel and economy.

- All data is free and public. All fetching and computing runs in GitHub Actions. The site is static (GitHub Pages).
- **Official alerts** (from NESO, National Gas, the Met Office, the Environment Agency, UKHSA) are shown as the issuer wrote them. They are never re-graded.
- **Derived statuses** (Normal, Watch, Stressed, Critical, or Unknown) come from the rules in [`config/rules.yaml`](config/rules.yaml). Each status on the site shows which rule fired, the inputs, the source of each input, and the time.

## Layout

| Path | What it is |
|---|---|
| `fetchers/<source>/` | One adapter per source. It returns `Observation[]` or `OfficialAlert[]`. It knows nothing about rules. |
| `pipeline/` | Data model, rules engine, history writer, run loop, health check. |
| `config/themes.yaml` | Themes and indicators (labels, units, chart length). |
| `config/rules.yaml` | Status rules, each with a rationale and a source for the rationale. |
| `site/` | Static frontend (Vite + TypeScript, GOV.UK Watch design system). |
| `tests/fixtures/` | Real responses recorded from each source. |
| `SOURCES.md` | One entry per source: URL, licence, attribution, cadence, earliest date, known issues. |

## Branches

| Branch | Content | How it is written |
|---|---|---|
| `main` | Code and config | By people |
| `data` | Latest snapshots (`overview.json`, `themes/*.json`, `events.json`, `health.json`, `rules.json`), history summaries (`series/<indicator>.json`) and pipeline state (`state/`) | Orphan branch. Each run force-pushes **one** commit, so the branch does not grow. |
| `history` | `history/<indicator>/<YYYY>/<MM>.parquet`, `history/_events/<YYYY>/<MM>.jsonl`, raw alert payloads in `history/_raw/`, `history/_coverage.json`, `history/_backfill.json` | Append only. One commit per run that has new data. Rows are at most half-hourly. |

## Workflows

| Workflow | When | What |
|---|---|---|
| `collect.yml` | Every 15 min (one long run) | One run loops for about 5 h 40 min. At :04, :19, :34 and :49 it runs each adapter whose cadence is due (15 min to 1 day), writes both data branches and starts `deploy-site`. Then it starts the next run. To stop collection, disable this workflow. |
| `deploy-site.yml` | After each `collect` slot, and on push to `main` (site changes) | Builds `site/`, copies the latest snapshot into `dist/data`, deploys to Pages. |
| `health.yml` | Hourly | Starts `collect` if no collect or backfill run is active. Fails if the last collection is older than 2 hours (GitHub sends an email). Once a day it re-enables its own schedule. Once a month it commits `.github/keepalive`. |
| `backfill.yml` | By hand | Loads history for one source, or all, into the `history` branch (see below). The collect loop stops at its next slot to let it run; backfill starts `collect` again when it ends. |
| `ci.yml` | Push and pull request | `ruff`, `pytest`, site build. |

The plan named separate fast, hourly, daily and weekly workflows. One `collect` workflow with per-adapter cadence does the same work. It also prevents two jobs from writing the data branches at the same time (concurrency group `data-writer`).

Why one long run: GitHub starts scheduled runs late or drops them when it is busy. On 8 December 2026 the 15-minute schedule ran twice in about 12 hours. A run that sleeps between slots keeps the 15-minute timing. GitHub's terms allow Actions use for the "production, testing, deployment, or publication" of the project; this collection makes the data that the site publishes. Public repositories have free standard runners, and a job can run for up to 6 hours.

## History and baselines

- **Backfill.** Actions → `backfill` → Run workflow. Choose a source (or `all`), and optionally a date range. Each month is idempotent, so a re-run is safe. A run stops starting new months after 5 hours; run it again from the month in the log. Sources and earliest dates are in `SOURCES.md`. A full run of `all` takes about 1 hour, most of it Elexon (2016 to now).
- **Baselines.** Once a day, and after each backfill, `collect` computes for each indicator and ISO week the 10th, 25th, 50th, 75th and 90th percentiles over the last 5 complete years (`pipeline/baselines.py`). For a series with one value a day or less, the window is the week plus the week before and after. A baseline with fewer than 3 years is provisional: rules can use it for Watch, never for Stressed or Critical.
- **Site.** Each theme page shows "Is this normal?" (the value against the usual range for this week), a recent-days chart and a "this year against past years" chart. The site reads `series/<indicator>.json`; there is no Parquet in the browser.

## Setup (once)

1. Make the repository **public**. Free Pages and unlimited Actions minutes need this. (The repository is private now.)
2. Settings → Pages → Source: **GitHub Actions**.
3. Settings → Actions → General → Workflow permissions: **Read and write**.
4. Actions → `collect` → **Run workflow** with `force` on. This creates the `data` and `history` branches and the first site.
5. Actions → `backfill` → **Run workflow** with `all`. The next `collect` run computes the baselines.

No secrets are necessary for Phase 1.

### Secrets for later phases

Add these as Actions secrets only when you want the keyed adapters. They are not used yet. Never put keys in the repository or in the frontend.

| Secret | Source | Phase |
|---|---|---|
| `METOFFICE_DATAHUB_KEY` | Met Office Weather DataHub | 3 |
| `GIE_API_KEY` | GIE AGSI+ / ALSI (gas storage) | 3 |
| `FUEL_FINDER_CLIENT_ID`, `FUEL_FINDER_CLIENT_SECRET` | Fuel Finder (forecourt prices) | 3 |
| `NATIONAL_HIGHWAYS_KEY` | National Highways DATEX II | 3 |
| `RDM_KEY` | Rail Data Marketplace | 3 |

## Run locally

```sh
uv venv --python 3.12 && uv pip install -e '.[dev]'
uv run pytest -q && uv run ruff check .
uv run python -m pipeline.run --data out/data --history out/history --force   # live fetch
cd site && npm ci && npm run data:local && npm run dev
```

## Licence and attribution

Contains public sector information licensed under the Open Government Licence v3.0. Each tile on the site names its source. See `SOURCES.md` for the attribution text of each source.
