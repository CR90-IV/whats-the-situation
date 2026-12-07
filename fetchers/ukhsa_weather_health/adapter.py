"""UKHSA weather-health alerts (heat and cold). England only.

The documented API host (api.ukhsa-dashboard.data.gov.uk/alerts/v1/...) returned 404 on 7 December 2026.
The dashboard's own proxy route works: ukhsa-dashboard.data.gov.uk/api/proxy/alerts/v1/{cold|heat}.
This route can change without notice; the adapter fails soft if it does.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, OfficialAlert, SourceRef

BASE = "https://ukhsa-dashboard.data.gov.uk/api/proxy/alerts/v1"
PUBLIC = "https://ukhsa-dashboard.data.gov.uk/weather-health-alerts"


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC) if s else None


def parse_summary(payload: bytes, kind: str, src: SourceRef, fetched_at: datetime) -> tuple[list[dict], Observation]:
    rows = json.loads(payload)
    regions = [{"code": r["geography_code"], "name": r["geography_name"], "status": r["status"],
                "refreshed": r.get("refresh_date")} for r in rows]
    not_green = sum(1 for r in rows if r["status"].lower() != "green")
    t = max((_dt(r.get("refresh_date")) for r in rows if r.get("refresh_date")), default=fetched_at)
    obs = Observation(indicator=f"health.wha.{kind}.regions", time=t, value=float(not_green), unit="regions",
                      geography="England", source=src, fetched_at=fetched_at)
    return regions, obs


def parse_detail(payload: bytes, kind: str, fetched_at: datetime) -> tuple[OfficialAlert, bytes]:
    r = json.loads(payload)
    text = r.get("text") or ""
    plain = " ".join(text.replace("</p>", " ").replace("<p>", "").split())
    return OfficialAlert(
        id=f"ukhsa.{kind}.{r['geography_code']}",
        issuer="UKHSA",
        type=f"{kind.title()}-health alert",
        level=r["status"],
        issued_at=_dt(r.get("refresh_date")) or fetched_at,
        valid_from=_dt(r.get("period_start")),
        valid_to=_dt(r.get("period_end")),
        areas=[r["geography_name"]],
        issuer_text=f"{r['status']} {kind}-health alert for {r['geography_name']}. {plain}"[:400],
        source_url=PUBLIC,
        fetched_at=fetched_at,
        source_id="ukhsa_weather_health",
    ), json.dumps(r, indent=1).encode()


class UkhsaWeatherHealthAdapter(Adapter):
    id = "ukhsa_weather_health"
    publisher = "UK Health Security Agency"
    attribution = "UKHSA data dashboard, Open Government Licence v3.0"
    cadence_minutes = 60
    stale_after_minutes = 26 * 60  # alerts refresh once a day at most
    issuers = ("UKHSA",)
    themes = ("weather",)

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        res = FetchResult(alerts=[])
        regions: dict[str, list[dict]] = {}
        for kind in ("cold", "heat"):
            u = f"{BASE}/{kind}"
            regs, obs = parse_summary(http.get(u, accept_json=True).content, kind, self.source(u, kind), now)
            regions[kind] = regs
            res.observations.append(obs)
            for r in regs:
                if r["status"].lower() == "green":
                    continue
                a, raw = parse_detail(http.get(f"{u}/{r['code']}", accept_json=True).content, kind, now)
                res.alerts.append(a)
                res.raw_alerts[a.id] = raw
        res.extras["regions"] = regions
        return res
