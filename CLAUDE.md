# Notes for agents

- Python 3.12. `uv run pytest -q` and `uv run ruff check .` must pass. Site: `cd site && npm run build`.
- One adapter per source in `fetchers/<source>/adapter.py`. An adapter returns observations and alerts only. Rules live in `config/rules.yaml`, never in adapters.
- Before you write or change an adapter, fetch the real endpoint once, save it under `tests/fixtures/<source>/`, and confirm field names and earliest dates. Add a `SOURCES.md` entry.
- Official alerts keep the issuer's own level and text. Do not re-grade them. Derived statuses must show rule id and version, inputs, sources and time.
- Store the raw payload of every official alert (`raw_alerts` in `FetchResult`).
- Never put keys in the repo or frontend. Use Actions secrets. `pipeline.http.redact_url` strips keys from stored URLs.
- Do not build keyed adapters (Met Office DataHub, GIE, Fuel Finder, National Highways, RDM) until the owner adds the secrets.
- Status in the UI uses icon + text, not only colour.
- Write user-facing text in plain, simple English.
