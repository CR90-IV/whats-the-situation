"""Phase 2: backfill, history store, baselines, ONS real-time indicators.

Fixtures recorded on 7 December 2026: Elexon FUELHH (15 Jan 2024), Carbon Intensity history (15 Jan 2024),
National Gas data items (10 to 16 Jan 2024), ONS workbooks published 3 December 2026.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest

from fetchers.carbon_intensity.adapter import CarbonIntensityAdapter
from fetchers.elexon.adapter import ElexonAdapter, parse_fuelinst
from fetchers.national_gas.adapter import NationalGasAdapter
from fetchers.ons_rti.adapter import OnsRtiAdapter, parse_flights, parse_fuel, parse_shipping
from pipeline import backfill
from pipeline.baselines import baseline_for, compute, summarise
from pipeline.config import indicators_by_id, rules
from pipeline.history import History, half_hourly, to_frame
from pipeline.models import Baseline, Observation, SourceRef
from pipeline.rules import Context, evaluate

FX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 7, 19, 30, tzinfo=UTC)
SRC = SourceRef(id="t", publisher="Test", url="https://example.org", licence="OGL", attribution="Test", official=True)


class Resp:
    def __init__(self, content: bytes):
        self.content = content


class FakeHttp:
    """Answers backfill requests from fixtures; records the URLs."""

    def __init__(self, routes: list[tuple[str, str]]):
        self.routes = routes
        self.requested: list[str] = []

    def get(self, url: str, accept_json: bool = False) -> Resp:
        self.requested.append(url)
        for key, path in self.routes:
            if key in url:
                return Resp((FX / path).read_bytes())
        if "system-prices" in url:
            return Resp(b'{"data":[]}')
        if "demand/outturn" in url:
            return Resp(b'{"data":[]}')
        raise AssertionError(f"no fixture for {url}")

    def close(self) -> None:
        pass


# ---------------------------------------------------------------- ONS real-time indicators
def test_ons_flights():
    obs = parse_flights((FX / "ons_rti/flights.xlsx").read_bytes(), SRC, NOW)
    daily = sorted((o for o in obs if o.indicator == "transport.flights.daily"), key=lambda o: o.time)
    assert daily[0].time == datetime(2019, 1, 2, tzinfo=UTC) and daily[0].value == 5147
    assert daily[-1].time == datetime(2026, 11, 29, tzinfo=UTC)
    assert all(o.geography == "UK" and o.unit == "flights" for o in obs)
    # The 7-day average is "[x]" for the first days: those rows are skipped, not zero.
    avg = [o for o in obs if o.indicator == "transport.flights.avg7"]
    assert min(o.time for o in avg) > daily[0].time and all(o.value > 0 for o in avg)


def test_ons_shipping_and_fuel():
    ship = parse_shipping((FX / "ons_rti/shipping.xlsx").read_bytes(), SRC, NOW)
    assert ship[0].time == datetime(2019, 1, 6, tzinfo=UTC) and ship[0].value == 396
    assert {o.indicator for o in ship} == {"trade.shipping.ct_visits"}
    fuel = parse_fuel((FX / "ons_rti/fuel.xlsx").read_bytes(), SRC, NOW)
    assert {o.indicator for o in fuel} == {"fuel.demand.per_txn", "fuel.sales.index"}
    assert all(o.unit.startswith("index") for o in fuel)


def test_ons_adapter_finds_latest_edition():
    http = FakeHttp([
        ("dailyukflightsdataset", "ons_rti/flights.xlsx"), ("weeklyshippingindicatorsdataset", "ons_rti/shipping.xlsx"),
        ("automotivefuelinsightsdataset", "ons_rti/fuel.xlsx"),
        ("dailyukflights/current/data", "ons_rti/flights_edition.json"),
        ("weeklyshippingindicators/2026/data", "ons_rti/shipping_edition.json"),
        ("automotivefuelspending/3december2026/data", "ons_rti/fuel_edition.json"),
        ("dailyukflights/data", "ons_rti/flights_page.json"), ("weeklyshippingindicators/data", "ons_rti/shipping_page.json"),
        ("automotivefuelspending/data", "ons_rti/fuel_page.json"),
    ])
    res = OnsRtiAdapter().fetch(http, NOW)
    assert not res.notes
    srcs = {o.source.url for o in res.observations}
    assert any(u.endswith("dailyukflightsdataset031226.xlsx") for u in srcs)
    assert all(o.published_at == datetime(2026, 12, 3, tzinfo=UTC) for o in res.observations[:5])


# ---------------------------------------------------------------- history store
def test_half_hourly_keeps_grid_rows_of_fine_series_only():
    obs = parse_fuelinst((FX / "elexon/fuelinst.json").read_bytes(), SRC, NOW)
    obs.append(Observation(indicator="elec.freq", time=NOW.replace(minute=7, second=15), value=50.01, unit="Hz",
                           source=SRC, fetched_at=NOW))
    out = half_hourly(to_frame(obs))
    wind = out.filter(pl.col("indicator") == "elec.gen.wind")["time"].to_list()
    assert wind and all(t.minute in (0, 30) and t.second == 0 for t in wind)
    assert out.filter(pl.col("indicator") == "elec.freq").height == 1  # one row per run: kept


def test_merge_is_idempotent_and_newest_fetch_wins(tmp_path):
    h = History(tmp_path)
    t = datetime(2024, 1, 15, 12, tzinfo=UTC)
    o1 = Observation(indicator="x.y", time=t, value=1.0, unit="u", source=SRC, fetched_at=NOW)
    o2 = Observation(indicator="x.y", time=t, value=2.0, unit="u", source=SRC, fetched_at=NOW + timedelta(hours=1))
    h.merge(to_frame([o1]))
    h.merge(to_frame([o2]))
    h.merge(to_frame([o1]))  # an older fetch again: must not win
    df = h.read("x.y")
    assert df.height == 1 and df["value_num"][0] == 2.0
    assert h.coverage()["x.y"]["first"] == "2024-01-15T12:00:00Z"


# ---------------------------------------------------------------- backfill
def test_backfill_months_and_chunks():
    assert list(backfill.months(date(2024, 1, 20), date(2024, 3, 5))) == [
        (date(2024, 1, 20), date(2024, 1, 31)), (date(2024, 2, 1), date(2024, 2, 29)), (date(2024, 3, 1), date(2024, 3, 5))]
    assert list(backfill.months(date(2018, 1, 1), date(2026, 12, 6), 1200)) == [(date(2018, 1, 1), date(2026, 12, 6))]
    assert len(list(backfill.chunks(date(2024, 1, 1), date(2024, 1, 31), 28))) == 2


def test_backfill_elexon_writes_partitions_and_log(tmp_path, monkeypatch):
    http = FakeHttp([("FUELHH/stream", "elexon/fuelhh_stream.json")])
    monkeypatch.setattr(backfill, "utcnow", lambda: NOW)
    e = backfill.run(tmp_path, "elexon", date(2024, 1, 15), date(2024, 1, 15), http=http)
    assert e["failed"] == [] and e["rows"] > 1000
    assert any("system-prices/2024-01-15" in u for u in http.requested)
    wind = History(tmp_path).read("elec.gen.wind")
    assert wind.height == 48 and wind["unit"][0] == "MW"
    assert History(tmp_path).backfill_log()[-1]["source"] == "elexon"


def test_backfill_gas_and_carbon(tmp_path, monkeypatch):
    monkeypatch.setattr(backfill, "utcnow", lambda: NOW)
    http = FakeHttp([("find-gas-data-download", "national_gas/data_items_history.csv"),
                     ("carbonintensity.org.uk/intensity", "carbon_intensity/history.json")])
    backfill.run(tmp_path, "national_gas", date(2024, 1, 10), date(2024, 1, 16), http=http)
    backfill.run(tmp_path, "carbon_intensity", date(2024, 1, 15), date(2024, 1, 15), http=http)
    h = History(tmp_path)
    assert h.read("gas.demand.actual").height == 7
    ci = h.read("elec.carbon")
    assert ci.height == 48 and ci["time"].dt.date().unique().to_list() == [date(2024, 1, 15)]


def test_backfill_refuses_live_only_source(tmp_path):
    with pytest.raises(SystemExit):
        backfill.run(tmp_path, "tfl_rail", None, None, http=FakeHttp([]))


def test_earliest_dates():
    today = date(2026, 12, 7)
    assert ElexonAdapter().earliest(today) == date(2016, 1, 1)
    assert CarbonIntensityAdapter().earliest(today) == date(2017, 9, 12)
    assert NationalGasAdapter().earliest(today) > date(2021, 12, 6)  # rolling 5-year window


# ---------------------------------------------------------------- baselines
def _synthetic(years: range, value_for_year) -> pl.DataFrame:
    rows = []
    for y in years:
        d = date(y, 1, 1)
        while d.year == y:
            rows.append(Observation(indicator="gas.demand.actual", time=datetime(d.year, d.month, d.day, 5, tzinfo=UTC),
                                    value=value_for_year(y, d), unit="mcm", source=SRC, fetched_at=NOW))
            d += timedelta(days=1)
    return to_frame(rows)


def test_baseline_uses_last_5_complete_years_and_widens_for_daily_data():
    ind = indicators_by_id()["gas.demand.actual"]
    df = _synthetic(range(2019, 2027), lambda y, d: 100.0 * (y - 2018))  # 100, 200, ... 800
    s = summarise(df, ind, date(2026, 12, 7))
    assert s["baseline"]["years"] == "2021–2025"
    w = next(x for x in s["baseline"]["weeks"] if x["w"] == 10)
    assert w["p10"] >= 300 and w["p90"] <= 700 and w["nYears"] == 5 and not w["provisional"]
    assert w["n"] == 5 * 21  # same week ±1 week, 7 days each, 5 years
    assert "±1 week" in s["baseline"]["method"]
    assert set(s["seasons"]) == {"2021", "2022", "2023", "2024", "2025", "2026"}
    assert s["daily"][-1][0] == "2026-12-31"


def test_baseline_with_2_years_is_provisional_and_only_used_for_watch():
    ind = indicators_by_id()["gas.demand.actual"]
    s = summarise(_synthetic(range(2024, 2026), lambda y, d: 50.0), ind, date(2026, 12, 7))
    b = baseline_for(s, datetime(2026, 3, 4, tzinfo=UTC))
    assert b is not None and b.provisional
    rail = indicators_by_id()["rail.operators.disrupted"]
    obs = Observation(indicator=rail.id, time=NOW, value=20, unit="operators", source=SRC, fetched_at=NOW)
    base = Baseline(p10=1, p25=2, p50=3, p75=4, p90=5, method="m", years="2024–2025", provisional=True)
    ctx = Context(now=NOW, latest={(rail.id, "GB"): obs}, alerts=[], stale_sources=set(), third_party_sources=set(),
                  baselines={rail.id: base}, history_start={}, issuer_sources={})
    by = {r.id: r for r in rules()}
    watch = evaluate(by["rail.disrupted.p75"], rail, ctx)
    stressed = evaluate(by["rail.disrupted.p90"], rail, ctx)
    assert watch.checked and watch.fired and "provisional" in watch.note
    assert not stressed.checked and "provisional" in stressed.note


def test_compute_writes_series_files(tmp_path):
    h = History(tmp_path / "h")
    h.merge(_synthetic(range(2020, 2027), lambda y, d: float(d.timetuple().tm_yday)))
    out = tmp_path / "data"
    s = compute(h, out, NOW)
    assert "gas.demand.actual" in s
    f = json.loads((out / "series" / "gas.demand.actual.json").read_text())
    assert {"baseline", "daily", "seasons", "unit"} <= f.keys()
    assert json.loads((out / "series" / "index.json").read_text())["gas.demand.actual"]["unit"] == "mcm"
