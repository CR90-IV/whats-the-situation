"""NESO Capacity Market Notices (gbcmn.nationalenergyso.com).

The site is a JavaScript app. It reads a JSON API on the same host:
``/api/notifications?types[]=1&types[]=4`` where type 1 is "CMN" (notice) and 4 is "CMN Expiry".
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import OfficialAlert

BASE = "https://gbcmn.nationalenergyso.com"
URL = f"{BASE}/api/notifications?from=0&number=20&order=desc&start=&end=&types%5B%5D=1&types%5B%5D=4"


def _ts(block: dict | None) -> datetime | None:
    if not block or not block.get("timestamp"):
        return None
    return datetime.fromtimestamp(int(block["timestamp"]), tz=UTC)


def parse_notifications(payload: bytes, now: datetime, fetched_at: datetime) -> tuple[list[OfficialAlert], dict]:
    """A CMN is in force from when it is posted until a later expiry is posted.

    As a guard against a missed expiry, a CMN also ends 12 hours after the end of its stated period.
    """
    results = json.loads(payload)["data"]["results"]
    results.sort(key=lambda r: r["posted"]["timestamp"])
    current: tuple[OfficialAlert, bytes] | None = None
    for r in results:
        tname = r["type"]["name"]
        posted = _ts(r["posted"])
        ext = r.get("extended") or {}
        if tname == "CMN Expiry":
            current = None
            continue
        if tname != "CMN":
            continue
        start, end = _ts(ext.get("startDate")), _ts(ext.get("endDate"))
        alert = OfficialAlert(
            id=f"neso.cmn.{r['id']}",
            issuer="NESO",
            type="Capacity Market Notice",
            level="Capacity Market Notice",
            issued_at=posted,
            valid_from=start,
            valid_to=end if end and end > (start or end) else None,
            areas=["GB"],
            issuer_text=r.get("title", "Electricity Capacity Market Notice"),
            source_url=BASE + "/",
            fetched_at=fetched_at,
            source_id="neso_cmn",
        )
        current = (alert, json.dumps(r, indent=1).encode())
    if current is None:
        return [], {}
    alert, raw = current
    guard_end = (alert.valid_to or alert.valid_from or alert.issued_at) + timedelta(hours=12)
    if now > guard_end:
        return [], {}
    return [alert], {alert.id: raw}


class NesoCmnAdapter(Adapter):
    id = "neso_cmn"
    publisher = "NESO Capacity Market Notices"
    attribution = "Capacity Market Notices from the National Energy System Operator (NESO)"
    licence = "NESO open data (terms on gbcmn.nationalenergyso.com)"
    cadence_minutes = 15
    stale_after_minutes = 60
    issuers = ("NESO",)
    themes = ("electricity",)

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        alerts, raw = parse_notifications(http.get(URL, accept_json=True).content, now, now)
        return FetchResult(alerts=alerts, raw_alerts=raw)
