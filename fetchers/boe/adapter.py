"""Bank of England Interactive Statistical Database, CSV endpoint. UK-wide."""

from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime, timedelta

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, SourceRef

SERIES = {
    "IUDBEDR": ("econ.bank_rate", "%", "Bank Rate"),
    "IUDMNPY": ("econ.gilt_10y", "%", "10-year gilt nominal par yield"),
    "XUDLUSS": ("econ.gbp_usd", "USD per GBP", "Sterling to US dollar"),
    "XUDLERS": ("econ.gbp_eur", "EUR per GBP", "Sterling to euro"),
}
BASE = "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp"


def url_for(start: datetime | date, end: datetime | date | None = None) -> str:
    to = f"{end:%d/%b/%Y}" if end else "now"
    return (f"{BASE}?csv.x=yes&Datefrom={start:%d/%b/%Y}&Dateto={to}&SeriesCodes={','.join(SERIES)}"
            "&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N")


def parse_csv(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    obs = []
    for r in csv.DictReader(io.StringIO(payload.decode("utf-8-sig"))):
        t = datetime.strptime(r["DATE"], "%d %b %Y").replace(tzinfo=UTC)
        for code, (ind, unit, _) in SERIES.items():
            v = (r.get(code) or "").strip()
            if v:
                obs.append(Observation(indicator=ind, time=t, value=float(v), unit=unit, geography="UK", source=src,
                                       fetched_at=fetched_at))
    return obs


class BoeAdapter(Adapter):
    id = "boe"
    publisher = "Bank of England"
    attribution = "Bank of England Database, Open Government Licence v3.0"
    cadence_minutes = 6 * 60
    stale_after_minutes = 4 * 24 * 60  # business-day series
    themes = ("economy",)
    history_from = "1975-01-02"  # Bank Rate and GBP/USD; 10-year gilt from 1993-11-01, GBP/EUR from 1999-01-04
    backfill_months = 1200  # one CSV request covers the full range

    def backfill(self, http: Http, start: date, end: date, now: datetime) -> list[Observation]:
        u = url_for(start, end)
        return parse_csv(http.get(u).content, self.source(u), now)

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        start = min(since or now - timedelta(days=90), now - timedelta(days=10))
        u = url_for(start)
        return FetchResult(observations=parse_csv(http.get(u).content, self.source(u), now))
