"""National Rail operator status, relayed by the TfL Unified API (open, no key needed at low volume).

This is a third-party relay of National Rail information. It is a fallback until the Rail Data
Marketplace feeds (Phase 3). Label it as third-party.
"""

from __future__ import annotations

import json
from datetime import datetime

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, SourceRef

URL = "https://api.tfl.gov.uk/line/mode/national-rail/status"
GOOD = 10  # TfL statusSeverity for "Good Service"


def parse_status(payload: bytes, src: SourceRef, fetched_at: datetime) -> tuple[list[Observation], list[dict]]:
    lines = json.loads(payload)
    table = []
    for ln in lines:
        statuses = ln.get("lineStatuses") or []
        worst = min(statuses, key=lambda s: s["statusSeverity"]) if statuses else None
        table.append({
            "id": ln["id"],
            "name": ln["name"],
            "status": worst["statusSeverityDescription"] if worst else "Unknown",
            "severity": worst["statusSeverity"] if worst else None,
            "link": (worst.get("reason") or "").strip() if worst else "",
        })
    disrupted = sum(1 for t in table if t["severity"] is not None and t["severity"] != GOOD)
    suspended = sum(1 for t in table if "suspend" in t["status"].lower())
    obs = [
        Observation(indicator="rail.operators.disrupted", time=fetched_at, value=float(disrupted), unit="operators",
                    source=src, fetched_at=fetched_at),
        Observation(indicator="rail.operators.suspended_share", time=fetched_at,
                    value=round(100 * suspended / len(table), 1) if table else 0.0, unit="%", source=src,
                    fetched_at=fetched_at),
        Observation(indicator="rail.operators.total", time=fetched_at, value=float(len(table)), unit="operators",
                    source=src, fetched_at=fetched_at),
    ]
    return obs, sorted(table, key=lambda t: (t["severity"] or 99, t["name"]))


class TflRailAdapter(Adapter):
    id = "tfl_rail"
    publisher = "Transport for London (relaying National Rail)"
    attribution = "Powered by TfL Open Data. Contains OS data © Crown copyright and database rights"
    licence = "TfL Open Data licence"
    official = False
    cadence_minutes = 15
    stale_after_minutes = 45
    themes = ("rail",)

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        obs, table = parse_status(http.get(URL, accept_json=True).content, self.source(URL), now)
        return FetchResult(observations=obs, extras={"operators": table})
