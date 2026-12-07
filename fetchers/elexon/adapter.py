"""Elexon Insights Solution API (data.elexon.co.uk/bmrs/api/v1). Open, no key.

Datasets used:
- FUELINST: generation by fuel type and interconnector flows, 5-minute.
- INDO / ITSDO via /demand/outturn: demand outturn, half-hourly.
- FREQ via /system/frequency: system frequency, 15-second.
- DISEBSP via /balancing/settlement/system-prices: system price, half-hourly.
- LOLPDRM via /forecast/system/loss-of-load: loss-of-load probability and de-rated margin.
- SYSWARN: NESO system warnings (Electricity Margin Notices and others).
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, time, timedelta

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, OfficialAlert, SourceRef
from pipeline.timeutil import iso, london_to_utc

BASE = "https://data.elexon.co.uk/bmrs/api/v1"
WARNINGS_PAGE = "https://bmrs.elexon.co.uk/system-warnings"

INTERCONNECTOR_NAMES = {
    "INTFR": "IFA (France)",
    "INTIFA2": "IFA2 (France)",
    "INTELEC": "ElecLink (France)",
    "INTNED": "BritNed (Netherlands)",
    "INTNEM": "Nemo (Belgium)",
    "INTNSL": "North Sea Link (Norway)",
    "INTVKL": "Viking Link (Denmark)",
    "INTGRNL": "Greenlink (Ireland)",
    "INTIRL": "Moyle (Northern Ireland)",
    "INTEW": "East West (Ireland)",
}
FUEL_NAMES = {
    "BIOMASS": "Biomass",
    "CCGT": "Gas (CCGT)",
    "OCGT": "Gas (OCGT)",
    "COAL": "Coal",
    "NUCLEAR": "Nuclear",
    "WIND": "Wind",
    "NPSHYD": "Hydro",
    "PS": "Pumped storage",
    "OIL": "Oil",
    "OTHER": "Other",
}

# SYSWARN warning types that are shown as official alerts. Others (IT outages, SO-SO trade
# price notices) are operational messages for market participants and are left out.
ALERT_TYPES = {
    "ELECTRICITY MARGIN NOTICE": "Electricity Margin Notice",
    "HIGH RISK OF DEMAND REDUCTION": "High Risk of Demand Reduction",
    "DEMAND CONTROL IMMINENT": "Demand Control Imminent",
    "NEGATIVE RESERVE ACTIVE POWER MARGIN": "Negative Reserve Active Power Margin",
    "OTHER": "System warning (other)",
}


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def parse_fuelinst(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    rows = json.loads(payload)
    if isinstance(rows, dict):
        rows = rows.get("data", [])
    obs: list[Observation] = []
    by_time: dict[datetime, dict[str, float]] = {}
    for r in rows:
        t = _dt(r["startTime"])
        by_time.setdefault(t, {})[r["fuelType"]] = float(r["generation"])
        pub = _dt(r["publishTime"])
        ft = r["fuelType"]
        ind = f"elec.ic.{ft.lower()}" if ft.startswith("INT") else f"elec.gen.{ft.lower()}"
        obs.append(Observation(indicator=ind, time=t, value=float(r["generation"]), unit="MW",
                               source=src, published_at=pub, fetched_at=fetched_at))
    for t, fuels in by_time.items():
        gen = sum(v for k, v in fuels.items() if not k.startswith("INT"))
        ic = sum(v for k, v in fuels.items() if k.startswith("INT"))
        obs.append(Observation(indicator="elec.gen.total", time=t, value=gen, unit="MW", source=src,
                               fetched_at=fetched_at))
        obs.append(Observation(indicator="elec.ic.net", time=t, value=ic, unit="MW", source=src,
                               fetched_at=fetched_at))
        if gen > 0 and "WIND" in fuels:
            obs.append(Observation(indicator="elec.share.wind", time=t, value=round(100 * fuels["WIND"] / gen, 1),
                                   unit="%", source=src, fetched_at=fetched_at))
    return obs


def latest_breakdown(observations: list[Observation]) -> dict:
    """Latest generation mix and interconnector flows, for the BarList on the electricity page."""
    gen = [o for o in observations if o.indicator.startswith("elec.gen.") and o.indicator != "elec.gen.total"]
    ics = [o for o in observations if o.indicator.startswith("elec.ic.") and o.indicator != "elec.ic.net"]
    if not gen:
        return {}
    t = max(o.time for o in gen)
    mix = sorted(
        ({"code": o.indicator.split(".")[-1].upper(), "name": FUEL_NAMES.get(o.indicator.split(".")[-1].upper(),
          o.indicator), "value": o.value} for o in gen if o.time == t),
        key=lambda x: -x["value"],
    )
    flows = sorted(
        ({"code": o.indicator.split(".")[-1].upper(),
          "name": INTERCONNECTOR_NAMES.get(o.indicator.split(".")[-1].upper(), o.indicator), "value": o.value}
         for o in ics if o.time == t),
        key=lambda x: -x["value"],
    )
    return {"time": iso(t), "generationMix": mix, "interconnectors": flows}


def parse_demand(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    rows = json.loads(payload)["data"]
    obs = []
    for r in rows:
        t = _dt(r["startTime"])
        if r.get("initialDemandOutturn") is not None:
            obs.append(Observation(indicator="elec.demand.indo", time=t, value=float(r["initialDemandOutturn"]),
                                   unit="MW", source=src, published_at=_dt(r["publishTime"]), fetched_at=fetched_at))
        if r.get("initialTransmissionSystemDemandOutturn") is not None:
            obs.append(Observation(indicator="elec.demand.itsdo", time=t,
                                   value=float(r["initialTransmissionSystemDemandOutturn"]), unit="MW", source=src,
                                   published_at=_dt(r["publishTime"]), fetched_at=fetched_at))
    return obs


def parse_frequency(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    """Keep the latest reading plus the min and max of the window, not every 15-second point."""
    rows = json.loads(payload)["data"]
    if not rows:
        return []
    rows.sort(key=lambda r: r["measurementTime"])
    last = rows[-1]
    t = _dt(last["measurementTime"])
    vals = [float(r["frequency"]) for r in rows]
    return [
        Observation(indicator="elec.freq", time=t, value=float(last["frequency"]), unit="Hz", source=src,
                    fetched_at=fetched_at),
        Observation(indicator="elec.freq.min", time=t, value=min(vals), unit="Hz", source=src,
                    fetched_at=fetched_at),
        Observation(indicator="elec.freq.max", time=t, value=max(vals), unit="Hz", source=src,
                    fetched_at=fetched_at),
    ]


def parse_system_prices(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    rows = json.loads(payload)["data"]
    return [
        Observation(indicator="elec.price.system", time=_dt(r["startTime"]), value=round(float(r["systemSellPrice"]), 2),
                    unit="£/MWh", source=src, published_at=_dt(r["createdDateTime"]), fetched_at=fetched_at)
        for r in rows
    ]


def parse_lolpdrm(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    """For each future half-hour keep the newest forecast. Report the lowest de-rated margin in the window."""
    rows = json.loads(payload)["data"]
    newest: dict[str, dict] = {}
    for r in rows:
        k = r["startTime"]
        if k not in newest or r["publishTime"] > newest[k]["publishTime"]:
            newest[k] = r
    if not newest:
        return []
    low = min(newest.values(), key=lambda r: r["deratedMargin"])
    hi_lolp = max(newest.values(), key=lambda r: r["lossOfLoadProbability"])
    pub = max(_dt(r["publishTime"]) for r in newest.values())
    return [
        Observation(indicator="elec.margin.derated.min", time=_dt(low["startTime"]), value=round(low["deratedMargin"]),
                    unit="MW", source=src, published_at=pub, fetched_at=fetched_at),
        Observation(indicator="elec.lolp.max", time=_dt(hi_lolp["startTime"]),
                    value=float(hi_lolp["lossOfLoadProbability"]), unit="probability", source=src,
                    published_at=pub, fetched_at=fetched_at),
    ]


_PERIOD = re.compile(
    r"from\s+(\d{1,2}):(\d{2})\s*hrs\s+to\s+(\d{1,2}):(\d{2})\s*hrs\s+on\s+\w+\s+(\d{2})/(\d{2})/(\d{4})",
    re.IGNORECASE | re.DOTALL,
)
_BETWEEN = re.compile(
    r"between\s+(\d{1,2}):(\d{2})\s+(\d{2})/(\d{2})/(\d{4})\s+to\s+(\d{1,2}):(\d{2})\s+(\d{2})/(\d{2})/(\d{4})", re.IGNORECASE
)


def _clean(text: str) -> str:
    return text.replace("\r", "").replace("\\n", "\n").strip()


def _period(text: str) -> tuple[datetime, datetime] | None:
    m = _PERIOD.search(text)
    if m:
        h1, m1, h2, m2, dd, mm, yy = (int(x) for x in m.groups())
        d = date(yy, mm, dd)
        start = london_to_utc(d, time(h1 % 24, m1))
        end = london_to_utc(d, time(h2 % 24, m2))
        if end <= start:
            end += timedelta(days=1)
        return start, end
    m = _BETWEEN.search(text)
    if m:
        h1, m1, d1, mo1, y1, h2, m2, d2, mo2, y2 = (int(x) for x in m.groups())
        return (london_to_utc(date(y1, mo1, d1), time(h1, m1)), london_to_utc(date(y2, mo2, d2), time(h2, m2)))
    return None


def parse_syswarn(payload: bytes, now: datetime, fetched_at: datetime) -> tuple[list[OfficialAlert], dict[str, bytes]]:
    """Return the system warnings that are in force at ``now``.

    An Electricity Margin Notice is in force from issue to the end of its period, unless a later
    cancellation names the same period. A re-issue for the same period replaces the earlier one.
    """
    rows = json.loads(payload)["data"]
    rows.sort(key=lambda r: r["publishTime"])
    active: dict[str, tuple[OfficialAlert, bytes]] = {}
    for r in rows:
        wtype = r["warningType"].strip().upper()
        if wtype not in ALERT_TYPES:
            continue
        text = _clean(r["warningText"])
        issued = _dt(r["publishTime"])
        if issued > now:
            continue
        period = _period(text)
        cancel = "CANCELLATION" in text.upper() or "HAS BEEN CANCELLED" in text.upper()
        key_period = f"{iso(period[0])}-{iso(period[1])}" if period else iso(issued)
        aid = f"neso.syswarn.{wtype.lower().replace(' ', '-')}.{key_period}"
        if cancel:
            active.pop(aid, None)
            continue
        valid_from, valid_to = period if period else (issued, issued + timedelta(hours=6))
        headline = next((ln.strip() for ln in text.split("\n") if ln.strip() and not ln.startswith("From")), text[:120])
        if wtype == "ELECTRICITY MARGIN NOTICE":
            m = re.search(r"shortfall\s+(\d+)\s*MW", text, re.IGNORECASE)
            headline = f"Electricity Margin Notice for {valid_from:%H:%M}" + (
                f" to {valid_to:%H:%M} UTC. Margin shortfall {m.group(1)} MW." if m else f" to {valid_to:%H:%M} UTC."
            )
        alert = OfficialAlert(
            id=aid,
            issuer="NESO",
            type=ALERT_TYPES[wtype],
            level=ALERT_TYPES[wtype] if wtype != "OTHER" else "Information",
            issued_at=issued,
            valid_from=valid_from,
            valid_to=valid_to,
            areas=["GB"],
            issuer_text=headline[:400],
            source_url=WARNINGS_PAGE,
            fetched_at=fetched_at,
            source_id="elexon.syswarn",
        )
        active[aid] = (alert, json.dumps(r, indent=1).encode())
    live = {k: v for k, v in active.items() if v[0].valid_to is None or v[0].valid_to > now}
    return [a for a, _ in live.values()], {k: raw for k, (_, raw) in live.items()}


class ElexonAdapter(Adapter):
    id = "elexon"
    publisher = "Elexon"
    attribution = "Contains BMRS data © Elexon Limited copyright and database right 2026"
    licence = "Elexon BMRS data licence (open, attribution required)"
    cadence_minutes = 15
    stale_after_minutes = 45
    issuers = ("NESO",)
    themes = ("electricity",)
    history_from = "2016-01-01"  # FUELHH starts 2016-01-01, demand 2016-02-29, system price 2015-11-06
    backfill_days = 28  # demand/outturn accepts at most 28 days

    def backfill(self, http: Http, start: date, end: date, now: datetime) -> list[Observation]:
        """Half-hourly history: generation by fuel (FUELHH), demand, system price (one request per day)."""
        obs: list[Observation] = []
        u = f"{BASE}/datasets/FUELHH/stream?settlementDateFrom={start}&settlementDateTo={end}"
        obs += parse_fuelinst(http.get(u).content, self.source(u, "fuelhh"), now)
        u = f"{BASE}/demand/outturn?settlementDateFrom={start}&settlementDateTo={end}&format=json"
        obs += parse_demand(http.get(u).content, self.source(u, "demand"), now)
        d = start
        while d <= end:
            u = f"{BASE}/balancing/settlement/system-prices/{d.isoformat()}?format=json"
            obs += parse_system_prices(http.get(u).content, self.source(u, "system-price"), now)
            d += timedelta(days=1)
        return obs

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        fetched = now
        since = max(since or now - timedelta(hours=48), now - timedelta(hours=48))
        res = FetchResult(alerts=[])

        u = f"{BASE}/datasets/FUELINST/stream?publishDateTimeFrom={iso(since)}&publishDateTimeTo={iso(now)}"
        res.observations += parse_fuelinst(http.get(u).content, self.source(u, "fuelinst"), fetched)
        res.extras["breakdown"] = latest_breakdown(res.observations)

        d0 = (now - timedelta(days=1)).date().isoformat()
        u = f"{BASE}/demand/outturn?settlementDateFrom={d0}&settlementDateTo={now.date().isoformat()}&format=json"
        res.observations += parse_demand(http.get(u).content, self.source(u, "demand"), fetched)

        u = f"{BASE}/system/frequency?from={iso(now - timedelta(minutes=15))}&to={iso(now)}&format=json"
        res.observations += parse_frequency(http.get(u).content, self.source(u, "freq"), fetched)

        for d in sorted({(now - timedelta(days=1)).date(), now.date()}):
            u = f"{BASE}/balancing/settlement/system-prices/{d.isoformat()}?format=json"
            res.observations += parse_system_prices(http.get(u).content, self.source(u, "system-price"), fetched)

        u = f"{BASE}/forecast/system/loss-of-load?from={iso(now)}&to={iso(now + timedelta(hours=24))}&format=json"
        res.observations += parse_lolpdrm(http.get(u).content, self.source(u, "lolpdrm"), fetched)

        u = (f"{BASE}/datasets/SYSWARN?publishDateTimeFrom={(now - timedelta(days=7)).date().isoformat()}"
             f"&publishDateTimeTo={(now + timedelta(days=1)).date().isoformat()}&format=json")
        res.alerts, res.raw_alerts = parse_syswarn(http.get(u).content, now, fetched)
        return res
