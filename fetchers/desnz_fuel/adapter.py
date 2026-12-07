"""DESNZ Weekly road fuel prices. The CSV URL changes each week, so read it from the GOV.UK content API."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime

from fetchers.base import Adapter, FetchResult
from pipeline.http import Http
from pipeline.models import Observation, SourceRef

CONTENT = "https://www.gov.uk/api/content/government/statistics/weekly-road-fuel-prices"
PAGE = "https://www.gov.uk/government/statistics/weekly-road-fuel-prices"


def csv_url(content: bytes) -> str:
    atts = json.loads(content)["details"]["attachments"]
    for a in atts:
        if a.get("content_type") == "text/csv" and "2018" in (a.get("title") or ""):
            return a["url"]
    raise ValueError("No 2018-onward CSV attachment on the GOV.UK page")


def parse_prices(payload: bytes, src: SourceRef, fetched_at: datetime) -> list[Observation]:
    reader = csv.reader(io.StringIO(payload.decode("utf-8-sig")))
    header = next(reader)
    i_petrol = next(i for i, h in enumerate(header) if h.startswith("ULSP") and "Pump price" in h)
    i_diesel = next(i for i, h in enumerate(header) if h.startswith("ULSD") and "Pump price" in h)
    obs = []
    for row in reader:
        if not row or not row[0].strip():
            continue
        t = datetime.strptime(row[0].strip(), "%d/%m/%Y").replace(tzinfo=UTC)
        for ind, i in (("fuel.price.petrol", i_petrol), ("fuel.price.diesel", i_diesel)):
            if row[i].strip():
                obs.append(Observation(indicator=ind, time=t, value=float(row[i]), unit="p/litre", geography="UK",
                                       source=src, fetched_at=fetched_at))
    return obs


class DesnzFuelAdapter(Adapter):
    id = "desnz_fuel"
    publisher = "Department for Energy Security and Net Zero"
    attribution = "DESNZ Weekly road fuel prices, Open Government Licence v3.0"
    cadence_minutes = 24 * 60
    stale_after_minutes = 9 * 24 * 60  # weekly series, published on Tuesdays
    themes = ("fuel",)

    def fetch(self, http: Http, now: datetime, since: datetime | None = None) -> FetchResult:
        url = csv_url(http.get(CONTENT, accept_json=True).content)
        return FetchResult(observations=parse_prices(http.get(url).content, self.source(url), now))
