"""Fail loudly if collection has stopped.

    python -m pipeline.healthcheck --data <data branch checkout> --max-age-minutes 120

Exit code 1 makes the GitHub Actions run fail, and GitHub then emails the repository owner.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from pipeline.timeutil import utcnow


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--max-age-minutes", type=int, default=120)
    a = ap.parse_args(argv)
    p = a.data / "overview.json"
    if not p.exists():
        print("FAIL: no overview.json on the data branch. Collection has never run.")
        return 1
    ov = json.loads(p.read_text())
    gen = datetime.fromisoformat(ov["generatedAt"].replace("Z", "+00:00"))
    age = utcnow() - gen
    failed = [s["id"] for s in ov.get("health", []) if s["state"] in ("failed", "stale")]
    print(f"Last run {ov['generatedAt']} ({int(age.total_seconds() // 60)} min ago). Stale or failed: {failed or 'none'}")
    if age > timedelta(minutes=a.max_age_minutes):
        print(f"FAIL: last successful run is older than {a.max_age_minutes} minutes.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
