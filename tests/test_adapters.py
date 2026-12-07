"""Adapter tests against recorded real responses (tests/fixtures/<source>/).

Fixtures were recorded on 7 December 2026. The Met Office "uk_synthetic.xml" fixture is synthetic
(the live feed had no warnings that day); it is labelled as such in the file.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from fetchers.boe.adapter import BoeAdapter, parse_csv
from fetchers.carbon_intensity.adapter import CarbonIntensityAdapter, parse_national, parse_regional
from fetchers.desnz_fuel.adapter import DesnzFuelAdapter, csv_url, parse_prices
from fetchers.ea_flood.adapter import EaFloodAdapter, parse_floods
from fetchers.elexon.adapter import (
    ElexonAdapter,
    latest_breakdown,
    parse_demand,
    parse_frequency,
    parse_fuelinst,
    parse_lolpdrm,
    parse_system_prices,
    parse_syswarn,
)
from fetchers.met_office_warnings.adapter import MetOfficeWarningsAdapter, parse_rss
from fetchers.national_gas.adapter import (
    NationalGasAdapter,
    parse_data_items,
    parse_latest_flows,
    parse_notifications,
)
from fetchers.neso_cmn.adapter import parse_notifications as parse_cmn
from fetchers.tfl_rail.adapter import TflRailAdapter, parse_status
from fetchers.ukhsa_weather_health.adapter import parse_detail, parse_summary

FX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 7, 19, 30, tzinfo=UTC)


def fx(path: str) -> bytes:
    return (FX / path).read_bytes()


# ---------------------------------------------------------------- Elexon
def test_fuelinst_generation_and_interconnectors():
    src = ElexonAdapter().source("https://example/FUELINST", "fuelinst")
    obs = parse_fuelinst(fx("elexon/fuelinst.json"), src, NOW)
    inds = {o.indicator for o in obs}
    assert {"elec.gen.wind", "elec.gen.ccgt", "elec.gen.total", "elec.ic.net", "elec.share.wind"} <= inds
    totals = [o for o in obs if o.indicator == "elec.gen.total"]
    assert all(o.unit == "MW" and o.value > 10_000 for o in totals)
    b = latest_breakdown(obs)
    assert b["generationMix"][0]["value"] >= b["generationMix"][-1]["value"]
    assert any(i["name"].startswith("IFA") for i in b["interconnectors"])


def test_demand_frequency_price_margin():
    ad = ElexonAdapter()
    d = parse_demand(fx("elexon/demand_outturn.json"), ad.source("u"), NOW)
    assert {o.indicator for o in d} == {"elec.demand.indo", "elec.demand.itsdo"}
    f = parse_frequency(fx("elexon/frequency.json"), ad.source("u"), NOW)
    assert [o.indicator for o in f] == ["elec.freq", "elec.freq.min", "elec.freq.max"]
    assert 49.0 < f[0].value < 51.0 and f[1].value <= f[0].value <= f[2].value
    p = parse_system_prices(fx("elexon/system_prices.json"), ad.source("u"), NOW)
    assert p and all(o.unit == "£/MWh" for o in p)
    m = parse_lolpdrm(fx("elexon/lolpdrm.json"), ad.source("u"), NOW)
    assert m[0].indicator == "elec.margin.derated.min" and m[0].value > 0


def test_syswarn_emn_is_active_during_its_period_and_cancellation_removes_it():
    payload = fx("elexon/syswarn.json")
    # 08:30 UK time on 7 Dec: the EMN for 07:00-12:00 is in force (issued 23:26 and 06:17, cancelled 11:27).
    alerts, raw = parse_syswarn(payload, datetime(2026, 12, 7, 8, 30, tzinfo=UTC), NOW)
    emn = [a for a in alerts if a.type == "Electricity Margin Notice"]
    assert len(emn) == 1, "a re-issue for the same period must replace the earlier notice"
    assert emn[0].valid_from == datetime(2026, 12, 7, 7, 0, tzinfo=UTC)
    assert emn[0].valid_to == datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
    assert "770 MW" in emn[0].issuer_text  # the 06:17 re-issue, not the 23:26 one
    assert emn[0].id in raw
    # After the cancellation at 11:27 UTC the notice is gone.
    later, _ = parse_syswarn(payload, datetime(2026, 12, 7, 11, 40, tzinfo=UTC), NOW)
    assert not [a for a in later if a.type == "Electricity Margin Notice"]


def test_syswarn_skips_operational_messages():
    alerts, _ = parse_syswarn(fx("elexon/syswarn.json"), NOW, NOW)
    assert all(a.type not in ("IT SYSTEMS OUTAGE", "SO-SO TRADES") for a in alerts)
    assert all(a.issuer == "NESO" for a in alerts)


# ---------------------------------------------------------------- NESO CMN
def test_cmn_expiry_ends_notice():
    alerts, _ = parse_cmn(fx("neso_cmn/notifications.json"), NOW, NOW)
    assert alerts == []  # newest record is an expiry (8 Jan 2025)


def test_cmn_active_when_no_expiry_after_it():
    import json
    d = json.loads(fx("neso_cmn/notifications.json"))
    d["data"]["results"] = [r for r in d["data"]["results"] if r["type"]["name"] == "CMN"][:1]
    posted = datetime.fromtimestamp(d["data"]["results"][0]["posted"]["timestamp"], tz=UTC)
    alerts, raw = parse_cmn(json.dumps(d).encode(), posted, posted)
    assert len(alerts) == 1 and alerts[0].type == "Capacity Market Notice" and alerts[0].id in raw


# ---------------------------------------------------------------- Carbon Intensity
def test_carbon_intensity():
    ad = CarbonIntensityAdapter()
    n = parse_national(fx("carbon_intensity/intensity.json"), ad.source("u"), NOW)
    assert n[0].indicator == "elec.carbon" and n[0].value == 229
    r, table = parse_regional(fx("carbon_intensity/regional.json"), ad.source("u"), NOW)
    assert len(r) == 14 and "GB" not in {o.geography for o in r}
    assert {"region", "value", "index"} <= table[0].keys()


# ---------------------------------------------------------------- National Gas
def test_gas_latest_flows_sections():
    obs, extras = parse_latest_flows(fx("national_gas/latest_flows.csv"), NationalGasAdapter().source("u"), NOW)
    by = {o.indicator: o for o in obs if o.indicator != "gas.supply.group"}
    assert by["gas.supply.total"].unit == "mcm/d" and 200 < by["gas.supply.total"].value < 600
    assert by["gas.linepack.actual"].unit == "mcm"
    assert by["gas.supply.total"].time == datetime(2026, 12, 7, 19, 22, tzinfo=UTC)  # GMT in December
    groups = {g["name"] for g in extras["supplyGroups"]}
    assert {"LNG", "Storage", "UKCS and Norway pipelines"} <= groups


def test_gas_data_items_newest_per_gas_day():
    obs = parse_data_items(fx("national_gas/data_items.csv"), NationalGasAdapter().source("u"), NOW)
    sap = sorted((o for o in obs if o.indicator == "gas.price.sap"), key=lambda o: o.time)
    assert [round(o.value, 4) for o in sap] == [6.7175, 6.9269]
    fc = [o for o in obs if o.indicator == "gas.demand.forecast" and o.time.day == 7]
    assert len(fc) == 1 and round(fc[0].value, 1) == 301.4  # the 19:00 update, not an earlier one
    assert not [o for o in obs if o.indicator == "gas.linepack.pclp1" and o.value == 0]


def test_gas_notifications_empty_and_gbn():
    assert parse_notifications(fx("national_gas/notifications.json"), NOW) == ([], {})
    payload = (b'{"data":{"ansMessages":[{"itemName":"ANS Messages","value":"A Gas Deficit Warning has been '
               b'issued","generatedTimeStamp":"07/12/2026 06:00:00"}],"gbnToday":{"itemName":"Gas Balancing '
               b'Notification - Today","value":"GBN issued for today","generatedTimeStamp":"07/12/2026 05:30:00"}}}')
    alerts, raw = parse_notifications(payload, NOW)
    assert {a.type for a in alerts} == {"Gas Deficit Warning", "Gas Balancing Notification"}
    assert set(raw) == {a.id for a in alerts}


# ---------------------------------------------------------------- EA floods
def test_ea_floods_skip_removed_warnings():
    alerts, raw, obs, by_area = parse_floods(fx("ea_flood/floods.json"), EaFloodAdapter().source("u"), NOW)
    assert all(a.level != "Warning no longer in force" for a in alerts)
    assert {o.indicator for o in obs} == {"flood.count.severe", "flood.count.warning", "flood.count.alert"}
    assert sum(o.value for o in obs) == len(alerts)
    assert all(a.source_url.startswith("https://check-for-flooding.service.gov.uk/") for a in alerts)


# ---------------------------------------------------------------- UKHSA
def test_ukhsa_summary_and_detail():
    regs, obs = parse_summary(fx("ukhsa_weather_health/cold.json"), "cold", BoeAdapter().source("u"), NOW)
    assert len(regs) == 9 and obs.value == 0
    detail = (b'{"status":"Amber","risk_score":9,"text":"<p>Significant impacts are likely.</p>",'
              b'"period_start":"2026-12-08T09:00:00Z","period_end":"2026-12-11T09:00:00Z",'
              b'"refresh_date":"2026-12-07T09:00:00Z","geography_name":"North East","geography_code":"E12000001"}')
    a, raw = parse_detail(detail, "cold", NOW)
    assert a.level == "Amber" and a.issuer == "UKHSA" and a.areas == ["North East"]
    assert "Significant impacts" in a.issuer_text


# ---------------------------------------------------------------- Met Office
def test_met_office_empty_feed():
    alerts, raw, obs, regions = parse_rss(fx("met_office_warnings/uk_empty.xml"),
                                          MetOfficeWarningsAdapter().source("u"), NOW)
    assert alerts == [] and all(o.value == 0 for o in obs)


def test_met_office_synthetic_items_drop_northern_ireland():
    now = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
    alerts, raw, obs, regions = parse_rss(fx("met_office_warnings/uk_synthetic.xml"),
                                          MetOfficeWarningsAdapter().source("u"), now)
    assert {a.level for a in alerts} == {"Yellow", "Amber"}
    assert not any("Northern Ireland" in a.areas[0] for a in alerts)
    wales = next(a for a in alerts if a.level == "Amber")
    assert wales.type == "Weather warning: rain"
    assert wales.valid_from == datetime(2026, 12, 6, 3, 0, tzinfo=UTC)
    assert regions == {"North West": ["Yellow"], "Wales": ["Amber"]}


# ---------------------------------------------------------------- TfL, DESNZ, BoE
def test_tfl_status():
    obs, table = parse_status(fx("tfl_rail/status.json"), TflRailAdapter().source("u"), NOW)
    vals = {o.indicator: o.value for o in obs}
    assert vals["rail.operators.total"] == 25 and vals["rail.operators.disrupted"] == 9
    assert TflRailAdapter.official is False


def test_desnz_prices():
    assert csv_url(fx("desnz_fuel/content.json")).endswith(".csv")
    obs = parse_prices(fx("desnz_fuel/weekly_prices.csv"), DesnzFuelAdapter().source("u"), NOW)
    last = max((o for o in obs if o.indicator == "fuel.price.diesel"), key=lambda o: o.time)
    assert last.value == 190.02 and last.time == datetime(2026, 11, 30, tzinfo=UTC)


def test_boe_series():
    obs = parse_csv(fx("boe/series.csv"), BoeAdapter().source("u"), NOW)
    assert {o.indicator for o in obs} == {"econ.bank_rate", "econ.gilt_10y", "econ.gbp_usd", "econ.gbp_eur"}
    assert all(o.geography == "UK" for o in obs)


@pytest.mark.parametrize("ad", [ElexonAdapter(), TflRailAdapter(), BoeAdapter()])
def test_source_ref_strips_keys(ad):
    s = ad.source("https://example.org/x?api_key=SECRET&a=1&token=T")
    assert "SECRET" not in s.url and "token" not in s.url and "a=1" in s.url
