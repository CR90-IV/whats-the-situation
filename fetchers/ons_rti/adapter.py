"""ONS real-time indicators (Excel files on www.ons.gov.uk). Open, no key.

Datasets used (each is one Excel workbook, published on Thursdays, about weekly):
- Daily UK flights (source: EUROCONTROL), from 2 January 2019.
- Weekly shipping indicators (source: exactEarth), cargo ships and tankers, from 6 January 2019.
- Automotive fuel spending insights (ONS and DESNZ), index 100 = same week of the previous year, from 2021.

The latest edition of each dataset is found through the page JSON (``<page>/data``), so a new file name
each week needs no code change.
"""

from __future__ import annotations

import io
import re
from datetime import UTC, date, datetime

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, SourceRef

ONS = "https://www.ons.gov.uk"
DATASETS = {
    "flights": "/economy/economicoutputandproductivity/output/datasets/dailyukflights",
    "shipping": "/economy/economicoutputandproductivity/output/datasets/weeklyshippingindicators",
    "fuel": "/economy/economicoutputandproductivity/output/datasets/automotivefuelspending",
}
INDEX_UNIT = "index (same week last year = 100)"


def _rows(xlsx: bytes, sheet_contains: str) -> list[tuple]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True, data_only=True)
    name = next((s for s in wb.sheetnames if sheet_contains.lower() in s.lower()), None)
    if name is None:
        raise ValueError(f"sheet with '{sheet_contains}' not found in {wb.sheetnames}")
    return list(wb[name].iter_rows(values_only=True))


def _table(rows: list[tuple], first_header: str) -> tuple[list[str], list[tuple]]:
    """Find the header row (its first non-empty cell matches first_header) and return header and body."""
    for i, r in enumerate(rows):
        cells = [str(c).strip() if c is not None else "" for c in r]
        if first_header in cells[:2]:
            return cells, [x for x in rows[i + 1:] if any(c is not None for c in x)]
    raise ValueError(f"header '{first_header}' not found")


def _num(v) -> float | None:
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.replace(",", ""))
        except ValueError:
            return None  # "[x]" means unavailable
    return None


def _day(v) -> datetime | None:
    if isinstance(v, datetime):
        return datetime(v.year, v.month, v.day, tzinfo=UTC)
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day, tzinfo=UTC)
    if isinstance(v, str):
        s = re.sub(r"\s+", " ", v.strip())
        for fmt in ("%d %B %Y", "%d %b %Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(s, fmt).replace(tzinfo=UTC)
            except ValueError:
                pass
    return None


def parse_flights(xlsx: bytes, src: SourceRef, fetched_at: datetime, published: datetime | None = None
                  ) -> list[Observation]:
    head, body = _table(_rows(xlsx, "Daily Flights"), "Date")
    i_nsa = next(i for i, h in enumerate(head) if "non-seasonally" in h.lower())
    i_avg = next(i for i, h in enumerate(head) if "seven-day" in h.lower())
    out = []
    for r in body:
        t = _day(r[0])
        if t is None:
            continue
        for i, ind in ((i_nsa, "transport.flights.daily"), (i_avg, "transport.flights.avg7")):
            v = _num(r[i])
            if v is not None:
                out.append(Observation(indicator=ind, time=t, value=v, unit="flights", geography="UK", source=src,
                                       published_at=published, fetched_at=fetched_at))
    return out


def parse_shipping(xlsx: bytes, src: SourceRef, fetched_at: datetime, published: datetime | None = None
                   ) -> list[Observation]:
    head, body = _table(_rows(xlsx, "Weekly C&T Visits"), "Week ending")
    i_date = head.index("Week ending")
    i_uk = head.index("All of UK")
    out = []
    for r in body:
        t, v = _day(r[i_date]), _num(r[i_uk])
        if t is not None and v is not None:
            out.append(Observation(indicator="trade.shipping.ct_visits", time=t, value=v, unit="visits",
                                   geography="UK", source=src, published_at=published, fetched_at=fetched_at))
    return out


def parse_fuel(xlsx: bytes, src: SourceRef, fetched_at: datetime, published: datetime | None = None
               ) -> list[Observation]:
    head, body = _table(_rows(xlsx, "Weekly Fuel"), "Week ending")
    cols = {"fuel.demand.per_txn": next(i for i, h in enumerate(head) if "quantity demand" in h.lower()),
            "fuel.sales.index": next(i for i, h in enumerate(head) if "road fuel sales" in h.lower())}
    out = []
    for r in body:
        t = _day(r[0])
        if t is None:
            continue
        for ind, i in cols.items():
            v = _num(r[i])
            if v is not None:
                out.append(Observation(indicator=ind, time=t, value=round(v, 2), unit=INDEX_UNIT, geography="UK",
                                       source=src, published_at=published, fetched_at=fetched_at))
    return out


PARSERS = {"flights": parse_flights, "shipping": parse_shipping, "fuel": parse_fuel}


def latest_file(page_json: bytes, edition_json: bytes, edition_uri: str) -> tuple[str, datetime | None]:
    import json

    e = json.loads(edition_json)
    f = e["downloads"][0]["file"]
    # The page has the date of the latest release; an edition keeps the date it was first published.
    rd = json.loads(page_json).get("description", {}).get("releaseDate") or e.get("description", {}).get("releaseDate")
    return f"{ONS}/file?uri={edition_uri}/{f}", (datetime.fromisoformat(rd.replace("Z", "+00:00")) if rd else None)


class OnsRtiAdapter(Adapter):
    id = "ons_rti"
    publisher = "Office for National Statistics"
    attribution = "Source: Office for National Statistics, real-time indicators, Open Government Licence v3.0"
    cadence_minutes = 24 * 60
    stale_after_minutes = 15 * 24 * 60  # published about weekly, sometimes with a gap
    themes = ("transport", "fuel")
    history_from = "2019-01-01"
    backfill_months = 1200  # one workbook holds the full history

    def _download(self, http: Http, name: str) -> tuple[bytes, str, datetime | None]:
        import json

        page = http.get(f"{ONS}{DATASETS[name]}/data", accept_json=True).content
        uri = json.loads(page)["datasets"][0]["uri"]
        ed = http.get(f"{ONS}{uri}/data", accept_json=True).content
        url, published = latest_file(page, ed, uri)
        return http.get(url).content, url, published

    def _all(self, http: Http, now: datetime) -> tuple[list[Observation], list[str]]:
        obs, notes = [], []
        for name, parse in PARSERS.items():
            try:
                b, url, pub = self._download(http, name)
                obs += parse(b, self.source(url, name), now, pub)
            except Exception as e:  # noqa: BLE001 - one workbook must not hide the others
                notes.append(f"{name}: {type(e).__name__}: {e}"[:200])
        if notes and not obs:
            raise RuntimeError("; ".join(notes))
        return obs, notes

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        obs, notes = self._all(http, now)
        return FetchResult(observations=obs, notes=notes)

    def backfill(self, http: Http, start: date, end: date, now: datetime) -> list[Observation]:
        obs, _ = self._all(http, now)
        return [o for o in obs if start <= o.time.date() <= end]
