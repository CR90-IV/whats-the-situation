"""Environment Agency Real-Time flood-monitoring API (environment.data.gov.uk/flood-monitoring). Open.

Attribution required by the API: "This uses Environment Agency flood and river level data from the
real-time data API (Beta)". Covers England only. SEPA (Scotland) and NRW (Wales) are Phase 4.
"""

from __future__ import annotations

import json
from datetime import datetime

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, OfficialAlert, SourceRef
from pipeline.timeutil import parse_local_naive

URL = "https://environment.data.gov.uk/flood-monitoring/id/floods"
PUBLIC_PAGE = "https://check-for-flooding.service.gov.uk/target-area/"

# The EA's own severity levels. 4 means the warning was removed in the last 24 hours.
SEVERITY = {1: "Severe flood warning", 2: "Flood warning", 3: "Flood alert"}
COUNT_INDICATORS = {1: "flood.count.severe", 2: "flood.count.warning", 3: "flood.count.alert"}


def _local(s: str | None) -> datetime | None:
    if not s:
        return None
    return parse_local_naive(s[:19], "%Y-%m-%dT%H:%M:%S")


def parse_floods(payload: bytes, src: SourceRef, now: datetime) -> tuple[list[OfficialAlert], dict, list[Observation], dict]:
    items = json.loads(payload)["items"]
    alerts, raw = [], {}
    counts = {1: 0, 2: 0, 3: 0}
    by_area: dict[str, dict[str, int]] = {}
    for it in items:
        lvl = int(it.get("severityLevel") or 4)
        if lvl not in SEVERITY:
            continue
        counts[lvl] += 1
        area = it.get("eaAreaName") or "Unknown"
        by_area.setdefault(area, {"severe": 0, "warning": 0, "alert": 0})[
            {1: "severe", 2: "warning", 3: "alert"}[lvl]] += 1
        fa = it.get("floodArea") or {}
        aid = f"ea.flood.{it['floodAreaID']}"
        alerts.append(OfficialAlert(
            id=aid, issuer="Environment Agency", type="Flood warning service",
            level=it.get("severity") or SEVERITY[lvl],
            issued_at=_local(it.get("timeRaised")) or now,
            areas=[x for x in [it.get("description"), fa.get("county"), area] if x],
            issuer_text=(it.get("description") or SEVERITY[lvl]).strip(),
            source_url=PUBLIC_PAGE + it["floodAreaID"], fetched_at=now, source_id="ea_flood",
        ))
        raw[aid] = json.dumps(it, indent=1).encode()
    obs = [Observation(indicator=ind, time=now, value=float(counts[lvl]), unit="count", geography="England",
                       source=src, fetched_at=now) for lvl, ind in COUNT_INDICATORS.items()]
    return alerts, raw, obs, by_area


class EaFloodAdapter(Adapter):
    id = "ea_flood"
    publisher = "Environment Agency"
    attribution = "This uses Environment Agency flood and river level data from the real-time data API (Beta)"
    cadence_minutes = 15
    stale_after_minutes = 45
    issuers = ("Environment Agency",)
    themes = ("water",)

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        alerts, raw, obs, by_area = parse_floods(http.get(URL, accept_json=True).content, self.source(URL), now)
        return FetchResult(observations=obs, alerts=alerts, raw_alerts=raw, extras={"byArea": by_area})
