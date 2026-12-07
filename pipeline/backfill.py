"""Load history for one source into the monthly partitions of the history branch.

    python -m pipeline.backfill --history out/history --source elexon [--from 2021-01-01] [--to 2026-11-30]

The work runs in month chunks. Each chunk is idempotent: a re-run merges the same rows again and the
newest fetch of each (indicator, geography, time) wins. A chunk that fails is reported and skipped,
so a re-run with the same range fills the gap. Without --from, the source's earliest date is used.
"""

from __future__ import annotations

import argparse
import sys
import time
import traceback
from datetime import date, timedelta
from pathlib import Path

from fetchers.registry import ADAPTERS, BY_ID
from pipeline.history import History, to_frame
from pipeline.http import Http
from pipeline.timeutil import iso, utcnow


def months(start: date, end: date, step: int = 1):
    cur = start
    while cur <= end:
        nxt = cur.replace(day=1)
        for _ in range(step):
            nxt = (nxt + timedelta(days=32)).replace(day=1)
        yield cur, min(end, nxt - timedelta(days=1))
        cur = nxt


def chunks(start: date, end: date, days: int):
    cur = start
    while cur <= end:
        stop = min(end, cur + timedelta(days=days - 1))
        yield cur, stop
        cur = stop + timedelta(days=1)


def backfillable() -> list[str]:
    return [a.id for a in ADAPTERS if a.history_from or a.history_window_days]


def run(history_dir: Path, source: str, start: date | None, end: date | None, http: Http | None = None,
        budget_seconds: float | None = None) -> dict:
    ad = BY_ID[source]
    now = utcnow()
    today = now.date()
    first = ad.earliest(today)
    if first is None:
        raise SystemExit(f"{source} is live only. It has no history to backfill.")
    start = max(start or first, first)
    end = min(end or today - timedelta(days=1), today - timedelta(days=1))
    hist = History(history_dir)
    http = http or Http()
    t0 = time.monotonic()
    done, failed, rows = [], [], 0
    try:
        for m0, m1 in months(start, end, ad.backfill_months):
            if budget_seconds and time.monotonic() - t0 > budget_seconds:
                print(f"Time budget used. Stopped before {m0}. Run again from {m0}.")
                break
            try:
                obs = []
                size = ad.backfill_days if ad.backfill_months == 1 else (m1 - m0).days + 1
                for c0, c1 in chunks(m0, m1, size):
                    obs += ad.backfill(http, c0, c1, now)
                n = hist.merge(to_frame(obs)) if obs else 0
                rows += len(obs)
                done.append(m0.isoformat()[:7])
                print(f"[{source}] {m0:%Y-%m}: {len(obs)} rows, {n} partitions")
            except Exception as e:  # noqa: BLE001 - one bad month must not stop the backfill
                failed.append({"month": m0.isoformat()[:7], "error": f"{type(e).__name__}: {e}"[:300]})
                print(f"[{source}] {m0:%Y-%m}: FAILED {e}", file=sys.stderr)
                traceback.print_exc(limit=2, file=sys.stderr)
    finally:
        http.close()
    entry = {"source": source, "from": start.isoformat(), "to": end.isoformat(), "at": iso(now),
             "months": len(done), "rows": rows, "failed": failed}
    hist.log_backfill(entry)
    return entry


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--history", type=Path, required=True)
    ap.add_argument("--source", required=True, help=f"one of: {', '.join(backfillable())}, or 'all'")
    ap.add_argument("--from", dest="start", type=date.fromisoformat)
    ap.add_argument("--to", dest="end", type=date.fromisoformat)
    ap.add_argument("--budget-minutes", type=float, default=300, help="stop starting new months after this time")
    a = ap.parse_args(argv)
    sources = backfillable() if a.source == "all" else a.source.split(",")
    bad = False
    for s in sources:
        e = run(a.history, s.strip(), a.start, a.end, budget_seconds=a.budget_minutes * 60 / len(sources))
        print(e)
        bad |= bool(e["failed"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
