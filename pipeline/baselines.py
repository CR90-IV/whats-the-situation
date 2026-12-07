"""Seasonal baselines and history summaries, computed once a day from the history branch.

Method (plan section 6): for each indicator and ISO week, p10, p25, p50, p75 and p90 of the values in
the same week over the last 5 complete years. For a series with one value a day or less, the window is
the same week plus the week before and after, so that each percentile uses enough values. A baseline
with fewer than 3 years is "provisional": rules may use it for Watch, never for Stressed or Critical.

Outputs:
- ``state/baselines.json`` on the data branch: the baseline for each indicator and week (rules use it).
- ``series/<indicator>.json`` on the data branch: daily means for the last 400 days, weekly means for
  each recent year, and the weekly baseline band (the site draws the 30-day and season charts from it).
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import polars as pl

from pipeline.config import Indicator, themes
from pipeline.history import History
from pipeline.models import Baseline
from pipeline.timeutil import iso

YEARS = 5
MIN_YEARS = 3
DAILY_DAYS = 400
SEASON_YEARS = 6  # this year and the 5 before it, for the season chart
PCTS = (10, 25, 50, 75, 90)


def _geography(df: pl.DataFrame, ind: Indicator) -> str | None:
    if ind.geography:
        return ind.geography
    if not df.height:
        return None
    geos = df["geography"].value_counts().sort("count", descending=True)["geography"].to_list()
    for g in ("GB", "UK"):
        if g in geos:
            return g
    return geos[0]


def _round(v: float | None, decimals: int | None) -> float | None:
    if v is None:
        return None
    return round(float(v), max(decimals if decimals is not None else 2, 1) + 1)


def summarise(df: pl.DataFrame, ind: Indicator, today: date) -> dict | None:
    """Baseline weeks, daily means and season lines for one indicator."""
    geo = _geography(df, ind)
    df = df.filter((pl.col("geography") == geo) & pl.col("value_num").is_not_null())
    if not df.height:
        return None
    df = df.with_columns(
        pl.col("time").dt.date().alias("day"),
        pl.col("time").dt.iso_year().alias("iy"),
        pl.col("time").dt.week().alias("w"),
    )
    unit = df["unit"].drop_nulls().tail(1).to_list()
    unit = unit[0] if unit else ind.unit
    dec = ind.decimals

    # One value a day or less: widen the window to 3 weeks.
    per_day = df.group_by("day").len()["len"].median() or 1
    sparse = per_day <= 1.0
    base_years = list(range(today.year - YEARS, today.year))  # complete years only
    hist = df.filter(pl.col("iy").is_in(base_years))
    weeks = []
    if hist.height:
        for w in range(1, 54):
            ws = [((w - 2) % 53) + 1, w, (w % 53) + 1] if sparse else [w]
            sub = hist.filter(pl.col("w").is_in(ws))
            if not sub.height:
                continue
            yrs = sorted(sub["iy"].unique().to_list())
            q = {f"p{p}": _round(sub["value_num"].quantile(p / 100, "linear"), dec) for p in PCTS}
            weeks.append({"w": w, **q, "n": sub.height, "years": f"{yrs[0]}–{yrs[-1]}" if len(yrs) > 1 else str(yrs[0]),
                          "nYears": len(yrs), "provisional": len(yrs) < MIN_YEARS})
    method = ("Same ISO week" + (" ±1 week" if sparse else "") +
              f" in the last {YEARS} complete years ({base_years[0]}–{base_years[-1]}): percentiles of all values.")

    d0 = today - timedelta(days=DAILY_DAYS)
    daily = (df.filter(pl.col("day") >= d0).group_by("day")
             .agg(pl.col("value_num").mean().alias("mean"), pl.col("value_num").min().alias("min"),
                  pl.col("value_num").max().alias("max"), pl.len().alias("n"))
             .sort("day"))
    seasons: dict[str, list] = {}
    sy = df.filter(pl.col("iy") >= today.year - SEASON_YEARS + 1).group_by(["iy", "w"]) \
        .agg(pl.col("value_num").mean().alias("mean")).sort(["iy", "w"])
    for (y,), g in sy.group_by(["iy"], maintain_order=True):
        seasons[str(y)] = [[int(w), _round(m, dec)] for w, m in zip(g["w"], g["mean"], strict=True)]
    return {
        "indicator": ind.id, "label": ind.label, "unit": unit, "geography": geo,
        "first": iso(df["time"].min()), "last": iso(df["time"].max()),
        "baseline": {"method": method, "years": f"{base_years[0]}–{base_years[-1]}", "weeks": weeks},
        "daily": [[d.isoformat(), _round(m, dec), _round(lo, dec), _round(hi, dec), int(n)]
                  for d, m, lo, hi, n in daily.iter_rows()],
        "seasons": seasons,
    }


def baseline_for(summary: dict, when: datetime) -> Baseline | None:
    w = when.isocalendar().week
    wk = next((x for x in summary["baseline"]["weeks"] if x["w"] == w), None)
    if wk is None:
        return None
    return Baseline(p10=wk["p10"], p25=wk["p25"], p50=wk["p50"], p75=wk["p75"], p90=wk["p90"],
                    method=summary["baseline"]["method"], years=wk["years"], provisional=wk["provisional"])


def compute(history: History, data_dir: Path, now: datetime) -> dict:
    """Write series/<indicator>.json for each value indicator that has history. Returns the summaries."""
    today = now.date()
    start = datetime(today.year - max(YEARS, SEASON_YEARS), 1, 1)
    out_dir = data_dir / "series"
    out_dir.mkdir(parents=True, exist_ok=True)
    have = set(history.indicators())
    summaries = {}
    for t in themes():
        for ind in t.indicators:
            if ind.kind != "value" or ind.id not in have:
                continue
            s = summarise(history.read(ind.id, start), ind, today)
            if s is None:
                continue
            s["computedAt"] = iso(now)
            summaries[ind.id] = s
            (out_dir / f"{ind.id}.json").write_text(json.dumps(s, separators=(",", ":")))
    index = {k: {"unit": v["unit"], "first": v["first"], "last": v["last"], "weeks": len(v["baseline"]["weeks"])}
             for k, v in summaries.items()}
    (out_dir / "index.json").write_text(json.dumps(index, indent=1))
    return summaries
