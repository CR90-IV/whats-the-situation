"""Met Office Weather Warnings, from the open regional RSS feed.

Name in the UI: "Met Office Weather Warnings" (NSWWS developer style guide). The keyed DataHub
Atom feed is Phase 3. Northern Ireland items are out of scope and are dropped.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, urlsplit

from lxml import etree

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, OfficialAlert, SourceRef
from pipeline.timeutil import london_to_utc

URL = "https://www.metoffice.gov.uk/public/data/PWSCache/WarningsRSS/Region/UK"
PAGE = "https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings"

_TITLE = re.compile(r"^(Yellow|Amber|Red)\s+warning\s+of\s+(.+?)\s+affecting\s+(.+)$", re.IGNORECASE)
_VALID = re.compile(r"valid from (\d{4}) \w{3} (\d{2})/(\d{2}) to (\d{4}) \w{3} (\d{2})/(\d{2})", re.IGNORECASE)

# Met Office warning regions mapped to the ONS regions on the dashboard map.
REGION_TO_MAP = {
    "orkney & shetland": ["Scotland"],
    "highlands & eilean siar": ["Scotland"],
    "grampian": ["Scotland"],
    "central, tayside & fife": ["Scotland"],
    "strathclyde": ["Scotland"],
    "sw scotland, lothian borders": ["Scotland"],
    "north east england": ["North East"],
    "north west england": ["North West"],
    "yorkshire & humber": ["Yorkshire and the Humber"],
    "east midlands": ["East Midlands"],
    "west midlands": ["West Midlands"],
    "east of england": ["East of England"],
    "london & south east england": ["London", "South East"],
    "south west england": ["South West"],
    "wales": ["Wales"],
}


def _hm(s: str) -> time:
    h, m = int(s[:2]), int(s[2:])
    return time(23, 59) if h == 24 else time(h, m)


def _valid(desc: str, year: int) -> tuple[datetime | None, datetime | None]:
    m = _VALID.search(desc)
    if not m:
        return None, None
    t1, d1, m1, t2, d2, m2 = m.groups()
    start = london_to_utc(date(year, int(m1), int(d1)), _hm(t1))
    end_year = year + 1 if int(m2) < int(m1) else year
    end = london_to_utc(date(end_year, int(m2), int(d2)), _hm(t2))
    return start, end


def parse_rss(payload: bytes, src: SourceRef, fetched_at: datetime) -> tuple[list[OfficialAlert], dict, list[Observation], dict]:
    root = etree.fromstring(payload)
    alerts, raw = [], {}
    by_map_region: dict[str, list[str]] = {}
    counts = {"Yellow": 0, "Amber": 0, "Red": 0}
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        desc = (item.findtext("description") or "").strip()
        link = (item.findtext("link") or "").strip()
        m = _TITLE.match(" ".join(title.split()))
        if not m:
            continue
        level, hazard, region = m.group(1).title(), m.group(2), m.group(3)
        if region.lower().startswith("northern ireland"):
            continue
        pub = item.findtext("pubDate")
        issued = parsedate_to_datetime(pub).astimezone(UTC) if pub else fetched_at
        vf, vt = _valid(desc, issued.year)
        if vt and vt < fetched_at:
            continue
        qs = parse_qs(urlsplit(link.replace("#?", "?")).query)
        wid = (qs.get("id") or [title])[0]
        aid = f"metoffice.{wid}.{re.sub(r'[^a-z0-9]+', '-', region.lower())}"
        areas = [region] + [a.strip() for a in desc.split(":", 1)[1].split(" valid from")[0].split(",")] if ":" in desc else [region]
        alerts.append(OfficialAlert(
            id=aid, issuer="Met Office", type=f"Weather warning: {hazard.lower()}", level=level,
            issued_at=issued, valid_from=vf, valid_to=vt, areas=[a for a in areas if a],
            issuer_text=title, source_url=link or PAGE, fetched_at=fetched_at, source_id="met_office_warnings",
        ))
        raw[aid] = etree.tostring(item, pretty_print=True)
        counts[level] += 1
        for r in REGION_TO_MAP.get(region.lower(), []):
            by_map_region.setdefault(r, []).append(level)
    obs = [Observation(indicator=f"weather.warnings.{k.lower()}", time=fetched_at, value=float(v), unit="count",
                       source=src, fetched_at=fetched_at) for k, v in counts.items()]
    return alerts, raw, obs, by_map_region


class MetOfficeWarningsAdapter(Adapter):
    id = "met_office_warnings"
    publisher = "Met Office"
    attribution = "Met Office Weather Warnings. Contains public sector information licensed under the Open Government Licence"
    cadence_minutes = 15
    stale_after_minutes = 45
    issuers = ("Met Office",)
    themes = ("weather",)

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        alerts, raw, obs, regions = parse_rss(http.get(URL).content, self.source(URL), now)
        return FetchResult(observations=obs, alerts=alerts, raw_alerts=raw, extras={"mapRegions": regions})
