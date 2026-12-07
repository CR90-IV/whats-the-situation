"""National Gas Transmission Data Portal (data.nationalgas.com). Open, no token.

Endpoints (found in the portal's own JavaScript, confirmed 7 December 2026):
- ``/api/latest-gas-flows-download``: CSV with several sections. 2-minute instantaneous flows (mcm/d)
  by entry point and terminal, total supply, total demand, demand by category, NTS linepack (mcm).
- ``/api/find-gas-data-download?ids=...``: CSV for catalogue data items (PUBOB ids).
- ``/api/notifications``: Active Notification System (ANS) messages and Gas Balancing Notifications.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, timedelta

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, OfficialAlert, SourceRef
from pipeline.timeutil import parse_local_naive

BASE = "https://data.nationalgas.com"
PORTAL = "https://data.nationalgas.com/"

# Data items. Units are as published; confirm against the item description in the catalogue.
DATA_ITEMS = {
    "PUBOB28": ("gas.demand.forecast", "mcm"),  # Demand Forecast, NTS, hourly update
    "PUBOB30": ("gas.linepack.pclp1", "mcm"),  # Predicted Closing Linepack (PCLP1)
    "PUBOB693": ("gas.linepack.opening", "mcm"),  # Opening linepack, actual
    "PUBOB603": ("gas.price.sap", "p/kWh"),  # SAP, Actual Day
    "PUBOB1859": ("gas.lng.stock", "GWh"),  # LNG Stock Level (aggregate LNG in store)
    "PUBOB637": ("gas.demand.actual", "mcm"),  # Demand Actual, NTS, D+1 (published the next day)
}
DATA_ITEM_NAMES = {
    "Demand Forecast, NTS, hourly update": "PUBOB28",
    "Predicted Closing Linepack (PCLP1)": "PUBOB30",
    "Opening linepack, actual": "PUBOB693",
    "SAP, Actual Day": "PUBOB603",
    "LNG Stock Level": "PUBOB1859",
    "Demand Actual, NTS, D+1": "PUBOB637",
}

# Entry points grouped by supply type. Pipeline terminals carry both UK Continental Shelf and
# Norwegian gas, so they are one group.
SUPPLY_GROUPS = {
    "LNG": {"GRAIN NTS 1", "GRAIN NTS 2", "MILFORD HAVEN - DRAGON", "MILFORD HAVEN - SOUTH HOOK"},
    "Storage": {"ALDBROUGH", "HORNSEA", "HOLE HOUSE FARM", "HOLFORD", "HILLTOP", "STUBLACH", "EASINGTON ROUGH ST"},
    "Interconnectors": {"BACTON BBL", "BACTON IC"},
}
PIPELINE_GROUP = "UKCS and Norway pipelines"

SECTION_INDICATORS = {
    "TOTAL SUPPLY": "gas.supply.total",
    "NTS Demand Flow": "gas.demand.total",
    "NTS Actual Linepack": "gas.linepack.actual",
    "Power Station Demand Flow": "gas.demand.power",
    "LDZ Offtake Flow": "gas.demand.ldz",
    "Industrial Demand Flow": "gas.demand.industrial",
    "Storage Demand Flow": "gas.demand.storage",
    "Interconnector Export Demand Flow": "gas.demand.export",
}


def parse_latest_flows(payload: bytes, src: SourceRef, fetched_at: datetime) -> tuple[list[Observation], dict]:
    text = payload.decode("utf-8-sig")
    section = ""
    rows: list[tuple[str, str, datetime, float]] = []
    for rec in csv.reader(io.StringIO(text)):
        if not rec or len(rec) < 4:
            continue
        if rec[1] == "Published Time":
            section = rec[0]
            continue
        try:
            rows.append((section, rec[0], parse_local_naive(rec[3], "%d/%m/%Y %H:%M:%S"), float(rec[2])))
        except ValueError:
            continue
    obs: list[Observation] = []
    latest: dict[tuple[str, str], tuple[datetime, float]] = {}
    for section, name, t, v in rows:
        key = (section, name)
        if key not in latest or t > latest[key][0]:
            latest[key] = (t, v)
    for (_section, name), (t, v) in latest.items():
        ind = SECTION_INDICATORS.get(name)
        if ind:
            unit = "mcm" if "linepack" in ind else "mcm/d"
            obs.append(Observation(indicator=ind, time=t, value=round(v, 2), unit=unit, source=src,
                                   fetched_at=fetched_at))
    # Supply by type, from entry points.
    groups: dict[str, float] = {}
    t_entry = None
    for (section, name), (t, v) in latest.items():
        if section != "Supply from entry points":
            continue
        t_entry = max(t_entry, t) if t_entry else t
        g = next((k for k, members in SUPPLY_GROUPS.items() if name in members), PIPELINE_GROUP)
        groups[g] = groups.get(g, 0.0) + v
    for g, v in groups.items():
        obs.append(Observation(indicator="gas.supply.group", time=t_entry, value=round(v, 2), unit="mcm/d",
                               geography=g, source=src, fetched_at=fetched_at))
    terminals = sorted(
        ({"name": name.title().replace("Terminal", "terminal"), "value": round(v, 2)}
         for (section, name), (t, v) in latest.items() if section == "Supply from terminals"),
        key=lambda x: -x["value"],
    )
    extras = {
        "supplyGroups": sorted(({"name": k, "value": round(v, 2)} for k, v in groups.items()), key=lambda x: -x["value"]),
        "terminals": terminals,
        "time": t_entry.isoformat() if t_entry else None,
    }
    return obs, extras


def parse_data_items(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    """Keep the newest value for each item and gas day ('Applicable For')."""
    newest: dict[tuple[str, str], tuple[datetime, float, datetime]] = {}
    for r in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        pid = DATA_ITEM_NAMES.get(r["Data Item"])
        if not pid or not r["Value"]:
            continue
        at = parse_local_naive(r["Applicable At"], "%d/%m/%Y %H:%M:%S")
        gas_day = r["Applicable For"]
        # The value applies to the gas day; store it at 05:00 UK time on that day (start of the gas day).
        day_start = parse_local_naive(gas_day + " 05:00:00", "%d/%m/%Y %H:%M:%S")
        key = (pid, gas_day)
        if key not in newest or at > newest[key][0]:
            newest[key] = (at, float(r["Value"]), day_start)
    obs = []
    for (pid, _), (at, v, day_start) in newest.items():
        ind, unit = DATA_ITEMS[pid]
        if ind == "gas.linepack.pclp1" and v == 0:
            continue  # the next-day placeholder row has value 0
        obs.append(Observation(indicator=ind, time=day_start, value=round(v, 4), unit=unit, source=src,
                               published_at=at, fetched_at=fetched_at))
    return obs


def parse_notifications(payload: bytes, fetched_at: datetime) -> tuple[list[OfficialAlert], dict]:
    data = json.loads(payload).get("data", {})
    alerts, raw = [], {}

    def items(v):
        if not v:
            return []
        return v if isinstance(v, list) else [v]

    for key, kind in (("ansMessages", "ANS"), ("gbnToday", "GBN"), ("gbnTomorrow", "GBN")):
        for m in items(data.get(key)):
            if not isinstance(m, dict) or not isinstance(m.get("generatedTimeStamp"), str):
                continue
            text = str(m.get("value") or "").strip()
            if not text:
                continue
            issued = parse_local_naive(m["generatedTimeStamp"], "%d/%m/%Y %H:%M:%S")
            if kind == "GBN":
                atype = "Gas Balancing Notification"
                level = "Gas Balancing Notification" + (" (tomorrow)" if key == "gbnTomorrow" else " (today)")
            elif "gas deficit warning" in text.lower():
                atype, level = "Gas Deficit Warning", "Gas Deficit Warning"
            else:
                atype, level = "ANS message", "Information"
            aid = f"nationalgas.{key}.{issued:%Y%m%dT%H%M}"
            alerts.append(OfficialAlert(
                id=aid, issuer="National Gas", type=atype, level=level, issued_at=issued,
                valid_from=issued, valid_to=issued + timedelta(days=1) if kind == "GBN" else None,
                areas=["GB"], issuer_text=text[:400], source_url=PORTAL, fetched_at=fetched_at,
                source_id="national_gas",
            ))
            raw[aid] = json.dumps(m, indent=1).encode()
    return alerts, raw


class NationalGasAdapter(Adapter):
    id = "national_gas"
    publisher = "National Gas Transmission"
    attribution = "Contains data from National Gas Transmission Data Portal"
    licence = "National Gas Transmission data portal terms (open, attribution)"
    cadence_minutes = 15
    stale_after_minutes = 45
    issuers = ("National Gas",)
    themes = ("gas",)
    # The data portal serves about 5 years of data items (earliest 2021-12-06 when checked on 2026-12-07).
    history_window_days = 1820
    backfill_days = 31

    @staticmethod
    def items_url(d0: str, d1: str) -> str:
        return (f"{BASE}/api/find-gas-data-download?applicableFor=Y&dateFrom={d0}&dateTo={d1}&dateType=GASDAY"
                f"&latestFlag=Y&ids={','.join(DATA_ITEMS)}&type=CSV")

    def backfill(self, http: Http, start: date, end: date, now: datetime) -> list[Observation]:
        u = self.items_url(start.isoformat(), end.isoformat())
        return parse_data_items(http.get(u).content, self.source(u, "items"), now)

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        res = FetchResult(alerts=[])
        u = f"{BASE}/api/latest-gas-flows-download"
        obs, extras = parse_latest_flows(http.get(u).content, self.source(u, "flows"), now)
        res.observations += obs
        res.extras.update(extras)
        d0 = (now - timedelta(days=3)).strftime("%Y-%m-%d")
        d1 = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        u = self.items_url(d0, d1)
        res.observations += parse_data_items(http.get(u).content, self.source(u, "items"), now)
        u = f"{BASE}/api/notifications"
        res.alerts, res.raw_alerts = parse_notifications(http.get(u, accept_json=True).content, now)
        return res
