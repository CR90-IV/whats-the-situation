"""NESO Carbon Intensity API (api.carbonintensity.org.uk). Open, no key."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, SourceRef

BASE = "https://api.carbonintensity.org.uk"


def _dt(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)


def parse_national(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    out = []
    for r in json.loads(payload)["data"]:
        i = r["intensity"]
        val = i.get("actual") if i.get("actual") is not None else i.get("forecast")
        if val is None:
            continue
        out.append(Observation(indicator="elec.carbon", time=_dt(r["from"]), value=float(val), unit="gCO2/kWh",
                               source=src, fetched_at=fetched_at))
    return out


def parse_regional(payload: bytes, src: SourceRef, fetched_at: datetime) -> tuple[list[Observation], list[dict]]:
    d = json.loads(payload)["data"][0]
    t = _dt(d["from"])
    obs, table = [], []
    for r in d["regions"]:
        if r["shortname"] in ("England", "Scotland", "Wales", "GB"):
            continue
        obs.append(Observation(indicator="elec.carbon.region", time=t, value=float(r["intensity"]["forecast"]),
                               unit="gCO2/kWh", geography=r["shortname"], source=src, fetched_at=fetched_at))
        table.append({"region": r["shortname"], "value": r["intensity"]["forecast"], "index": r["intensity"]["index"]})
    return obs, table


class CarbonIntensityAdapter(Adapter):
    id = "carbon_intensity"
    publisher = "NESO Carbon Intensity API"
    attribution = "Carbon Intensity API, NESO, CC BY 4.0"
    licence = "CC BY 4.0"
    cadence_minutes = 30
    stale_after_minutes = 90
    themes = ("electricity",)
    history_from = "2017-09-12"  # national; regional starts 2018-05-11 (not backfilled)
    backfill_days = 28

    def backfill(self, http: Http, start: date, end: date, now: datetime) -> list[Observation]:
        u = f"{BASE}/intensity/{start.isoformat()}T00:00Z/{(end + timedelta(days=1)).isoformat()}T00:00Z"
        obs = parse_national(http.get(u, accept_json=True).content, self.source(u, "national"), now)
        return [o for o in obs if start <= o.time.date() <= end]

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        u = f"{BASE}/intensity"
        obs = parse_national(http.get(u, accept_json=True).content, self.source(u, "national"), now)
        u = f"{BASE}/regional"
        robs, table = parse_regional(http.get(u, accept_json=True).content, self.source(u, "regional"), now)
        return FetchResult(observations=obs + robs, extras={"regional": table})
