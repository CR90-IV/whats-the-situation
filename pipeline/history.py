"""History store on the append-only ``history`` branch.

Layout (paths are relative to the branch root):
    history/_staging/<YYYY-MM-DD>/<run>.parquet   new observations from each run
    history/<indicator>/<YYYY>/<MM>.parquet       monthly partitions (written by compaction)
    history/_events/<YYYY>/<MM>.jsonl             events log, one JSON object per line
    history/_raw/<source>/<YYYY>/<MM>/<id>.<hash>.<ext>  raw issuer payload of each official alert
    history/_coverage.json                        first and last date for each indicator

Each run writes one small staging file. Compaction merges whole days that are complete
into the monthly files once a day, so a monthly file is rewritten at most once a day.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import polars as pl

from pipeline.models import Event, Observation
from pipeline.timeutil import iso

SCHEMA = {
    "indicator": pl.Utf8,
    "time": pl.Datetime("us", "UTC"),
    "value_num": pl.Float64,
    "value_str": pl.Utf8,
    "unit": pl.Utf8,
    "geography": pl.Utf8,
    "source_id": pl.Utf8,
    "published_at": pl.Datetime("us", "UTC"),
    "fetched_at": pl.Datetime("us", "UTC"),
}
KEY = ["indicator", "geography", "time"]


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:120]


def to_frame(obs: list[Observation]) -> pl.DataFrame:
    rows = [{
        "indicator": o.indicator,
        "time": o.time,
        "value_num": float(o.value) if not isinstance(o.value, str) else None,
        "value_str": o.value if isinstance(o.value, str) else None,
        "unit": o.unit,
        "geography": o.geography,
        "source_id": o.source.id,
        "published_at": o.published_at,
        "fetched_at": o.fetched_at,
    } for o in obs]
    return pl.DataFrame(rows, schema=SCHEMA)


def half_hourly(df: pl.DataFrame) -> pl.DataFrame:
    """Keep history at most half-hourly.

    For a series that arrives on a grid finer than 30 minutes (for example 5-minute FUELINST), keep only
    the rows at :00 and :30. Series with one row per run are kept as they are. Live charts use the full
    detail from the data branch; history only needs half-hourly rows for baselines and long charts."""
    if df.height < 2:
        return df
    fine = (df.sort("time").group_by(["indicator", "geography"])
            .agg(pl.col("time").diff().min().alias("gap"))
            .filter(pl.col("gap") < pl.duration(minutes=30))
            .select(["indicator", "geography"]))
    if not fine.height:
        return df
    on_grid = (pl.col("time").dt.minute().is_in([0, 30])) & (pl.col("time").dt.second() == 0)
    mark = fine.with_columns(pl.lit(True).alias("_fine"))
    return (df.join(mark, on=["indicator", "geography"], how="left", nulls_equal=True)
            .filter(pl.col("_fine").is_null() | on_grid).drop("_fine"))


class History:
    def __init__(self, root: Path):
        self.root = root
        self.base = root / "history"

    # ---------- observations
    def stage(self, obs: list[Observation], run_id: str, now: datetime) -> Path | None:
        if not obs:
            return None
        p = self.base / "_staging" / now.strftime("%Y-%m-%d") / f"{_safe(run_id)}.parquet"
        p.parent.mkdir(parents=True, exist_ok=True)
        to_frame(obs).pipe(half_hourly).write_parquet(p, compression="zstd")
        return p

    def compact(self, now: datetime) -> list[str]:
        """Merge staging days before today (UTC) into monthly partitions. Returns the days merged."""
        staging = self.base / "_staging"
        if not staging.exists():
            return []
        today = now.strftime("%Y-%m-%d")
        days = sorted(d for d in staging.iterdir() if d.is_dir() and d.name < today)
        if not days:
            return []
        files = [f for d in days for f in d.glob("*.parquet")]
        new = pl.concat([pl.read_parquet(f) for f in files], how="vertical_relaxed") if files else None
        if new is not None and new.height:
            self.merge(new)
        for f in files:
            f.unlink()
        for d in days:
            if not any(d.iterdir()):
                d.rmdir()
        return [d.name for d in days]

    def merge(self, new: pl.DataFrame) -> int:
        """Merge rows into the monthly partitions. Idempotent: the newest fetch of each key wins.

        Returns the number of partitions written."""
        if not new.height:
            return 0
        coverage = self.coverage()
        new = new.with_columns(pl.col("time").dt.strftime("%Y").alias("_y"), pl.col("time").dt.strftime("%m").alias("_m"))
        n = 0
        for (ind, y, m), part in new.group_by(["indicator", "_y", "_m"]):
            path = self.base / _safe(ind) / y / f"{m}.parquet"
            part = part.drop(["_y", "_m"])
            if path.exists():
                part = pl.concat([pl.read_parquet(path), part], how="vertical_relaxed")
            part = part.sort("fetched_at").unique(subset=KEY, keep="last").sort(["geography", "time"])
            path.parent.mkdir(parents=True, exist_ok=True)
            part.write_parquet(path, compression="zstd")
            n += 1
            first, last = part["time"].min(), part["time"].max()
            c = coverage.setdefault(ind, {"first": iso(first), "last": iso(last)})
            c["first"] = min(c["first"], iso(first))
            c["last"] = max(c["last"], iso(last))
        self.write_coverage(coverage)
        return n

    def read(self, indicator: str, start: datetime | None = None) -> pl.DataFrame:
        """All stored rows for one indicator (monthly partitions only, not today's staging)."""
        d = self.base / _safe(indicator)
        files = sorted(d.glob("*/*.parquet")) if d.exists() else []
        if start is not None:
            files = [f for f in files if f"{f.parent.name}/{f.stem}" >= start.strftime("%Y/%m")]
        if not files:
            return pl.DataFrame(schema=SCHEMA)
        return pl.concat([pl.read_parquet(f) for f in files], how="vertical_relaxed")

    def indicators(self) -> list[str]:
        return sorted(p.name for p in self.base.iterdir() if p.is_dir() and not p.name.startswith("_")) \
            if self.base.exists() else []

    def backfill_log(self) -> list[dict]:
        p = self.base / "_backfill.json"
        return json.loads(p.read_text()) if p.exists() else []

    def log_backfill(self, entry: dict) -> None:
        p = self.base / "_backfill.json"
        log = json.loads(p.read_text()) if p.exists() else []
        log.append(entry)
        p.write_text(json.dumps(log[-500:], indent=1))

    def coverage(self) -> dict:
        p = self.base / "_coverage.json"
        return json.loads(p.read_text()) if p.exists() else {}

    def write_coverage(self, cov: dict) -> None:
        p = self.base / "_coverage.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cov, indent=1, sort_keys=True))

    # ---------- events
    def append_events(self, events: list[Event]) -> None:
        for e in events:
            p = self.base / "_events" / e.time.strftime("%Y") / f"{e.time.strftime('%m')}.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open("a") as fh:
                fh.write(json.dumps(e.dump(), sort_keys=True) + "\n")

    # ---------- raw alert payloads
    def store_raw(self, source_id: str, alert_id: str, payload: bytes, now: datetime) -> str:
        """Store the payload once per distinct content. Returns the path relative to the branch root."""
        h = hashlib.sha256(payload).hexdigest()[:12]
        ext = "xml" if payload.lstrip().startswith(b"<") else "json"
        rel = Path("history/_raw") / _safe(source_id) / now.strftime("%Y") / now.strftime("%m") / f"{_safe(alert_id)}.{h}.{ext}"
        p = self.root / rel
        if not p.exists():
            # Same content stored earlier in another month: reuse that path.
            prior = list((self.base / "_raw" / _safe(source_id)).glob(f"*/*/{_safe(alert_id)}.{h}.{ext}"))
            if prior:
                return str(prior[0].relative_to(self.root))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(payload)
        return str(rel)
