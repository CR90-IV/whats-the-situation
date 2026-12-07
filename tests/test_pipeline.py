"""Rules engine and end-to-end run tests. No network: a fake HTTP client serves the fixtures."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import pytest

from pipeline.config import rules, themes
from pipeline.models import OfficialAlert
from pipeline.rules import Context, assess_all
from pipeline.run import run

FX = Path(__file__).parent / "fixtures"

ROUTES = [  # (substring of URL, fixture path)
    ("FUELINST", "elexon/fuelinst.json"),
    ("demand/outturn", "elexon/demand_outturn.json"),
    ("system/frequency", "elexon/frequency.json"),
    ("system-prices", "elexon/system_prices.json"),
    ("loss-of-load", "elexon/lolpdrm.json"),
    ("SYSWARN", "elexon/syswarn.json"),
    ("gbcmn.nationalenergyso.com", "neso_cmn/notifications.json"),
    ("carbonintensity.org.uk/intensity", "carbon_intensity/intensity.json"),
    ("carbonintensity.org.uk/regional", "carbon_intensity/regional.json"),
    ("latest-gas-flows-download", "national_gas/latest_flows.csv"),
    ("find-gas-data-download", "national_gas/data_items.csv"),
    ("nationalgas.com/api/notifications", "national_gas/notifications.json"),
    ("flood-monitoring", "ea_flood/floods.json"),
    ("alerts/v1/cold", "ukhsa_weather_health/cold.json"),
    ("alerts/v1/heat", "ukhsa_weather_health/heat.json"),
    ("WarningsRSS", "met_office_warnings/uk_empty.xml"),
    ("api.tfl.gov.uk", "tfl_rail/status.json"),
    ("api/content/government/statistics/weekly-road-fuel-prices", "desnz_fuel/content.json"),
    ("CSV__2018", "desnz_fuel/weekly_prices.csv"),
    ("bankofengland", "boe/series.csv"),
    ("dailyukflightsdataset", "ons_rti/flights.xlsx"),
    ("weeklyshippingindicatorsdataset", "ons_rti/shipping.xlsx"),
    ("automotivefuelinsightsdataset", "ons_rti/fuel.xlsx"),
    ("dailyukflights/current/data", "ons_rti/flights_edition.json"),
    ("weeklyshippingindicators/2026/data", "ons_rti/shipping_edition.json"),
    ("automotivefuelspending/3december2026/data", "ons_rti/fuel_edition.json"),
    ("dailyukflights/data", "ons_rti/flights_page.json"),
    ("weeklyshippingindicators/data", "ons_rti/shipping_page.json"),
    ("automotivefuelspending/data", "ons_rti/fuel_page.json"),
]


@dataclass
class Resp:
    content: bytes


class FakeHttp:
    def __init__(self, overrides: dict[str, bytes] | None = None, fail: set[str] | None = None):
        self.requested: list[str] = []
        self.overrides = overrides or {}
        self.fail = fail or set()

    def get(self, url: str, **_) -> Resp:
        for key in self.fail:
            if key in url:
                raise RuntimeError(f"simulated failure for {key}")
        for key, body in self.overrides.items():
            if key in url:
                self.requested.append(url)
                return Resp(body)
        for key, path in ROUTES:
            if key in url:
                self.requested.append(url)
                return Resp((FX / path).read_bytes())
        raise AssertionError(f"no fixture for {url}")

    def close(self) -> None:
        pass


def test_config_is_consistent():
    ids = {i.id for t in themes() for i in t.indicators}
    assert all(r.indicator in ids for r in rules())
    for t in themes():
        assert t.headline in {i.id for i in t.indicators}, t.id
    for r in rules():
        assert r.plain_text and r.rationale and r.rationale_source


def _ctx(alerts: list[OfficialAlert], now: datetime) -> Context:
    return Context(now=now, latest={}, alerts=alerts, stale_sources=set(), third_party_sources=set(),
                   baselines={}, history_start={}, issuer_sources={"NESO": {"elexon", "neso_cmn"}})


def _alert(issuer: str, type_: str, level: str, now: datetime) -> OfficialAlert:
    return OfficialAlert(id=f"x.{level}", issuer=issuer, type=type_, level=level, issued_at=now, issuer_text="t",
                         source_url="https://example.org", fetched_at=now)


def test_highest_rule_wins_and_names_alert():
    now = datetime(2026, 12, 7, 9, tzinfo=UTC)
    alerts = [_alert("NESO", "Capacity Market Notice", "Capacity Market Notice", now),
              _alert("NESO", "Electricity Margin Notice", "Electricity Margin Notice", now)]
    out = assess_all(_ctx(alerts, now), {})
    a = out["elec.notices"]
    assert a.status == "stressed" and a.rule_id == "elec.emn.v1"
    assert set(a.triggered_by_alerts) == {"x.Capacity Market Notice", "x.Electricity Margin Notice"}
    assert out["theme:electricity"].status == "stressed"
    assert "Set by NESO system notices in force" in out["theme:electricity"].reason


def test_since_is_kept_while_status_is_unchanged():
    t0 = datetime(2026, 12, 7, 9, tzinfo=UTC)
    t1 = datetime(2026, 12, 7, 10, tzinfo=UTC)
    alerts = [_alert("Met Office", "Weather warning: wind", "Yellow", t0)]
    first = assess_all(_ctx(alerts, t0), {})
    prev = {k: {"status": a.status, "since": a.since, "previousStatus": a.previous_status} for k, a in first.items()}
    second = assess_all(_ctx(alerts, t1), prev)
    assert second["weather.warnings"].status == "watch" and second["weather.warnings"].since == t0


def test_baseline_rules_are_reported_as_not_checked():
    from pipeline.models import Observation, SourceRef

    now = datetime(2026, 12, 7, 9, tzinfo=UTC)
    ctx = _ctx([], now)
    src = SourceRef(id="tfl_rail", publisher="TfL", url="https://api.tfl.gov.uk", licence="l", attribution="a",
                    official=False)
    ctx.latest[("rail.operators.disrupted", "GB")] = Observation(
        indicator="rail.operators.disrupted", time=now, value=9, unit="operators", source=src, fetched_at=now)
    ctx.third_party_sources = {"tfl_rail"}
    a = assess_all(ctx, {})["rail.operators.disrupted"]
    assert a.status == "unknown"
    assert any("no baseline yet" in n for n in a.confidence_notes)
    assert any("third-party" in n for n in a.confidence_notes)


def test_flood_alerts_do_not_change_status_but_count_threshold_works():
    now = datetime(2026, 12, 7, 9, tzinfo=UTC)
    alerts = [_alert("Environment Agency", "Flood warning service", "Flood alert", now)]
    assert assess_all(_ctx(alerts, now), {})["flood.alerts"].status == "normal"
    many = [OfficialAlert(id=f"s{i}", issuer="Environment Agency", type="Flood warning service",
                          level="Severe flood warning", issued_at=now, issuer_text="t", source_url="u",
                          fetched_at=now) for i in range(10)]
    assert assess_all(_ctx(many, now), {})["flood.alerts"].status == "critical"


# ---------------------------------------------------------------- end to end
def test_run_writes_snapshots_events_and_history(tmp_path: Path):
    data, hist = tmp_path / "data", tmp_path / "history"
    # Run 1: 22:00 on 6 Dec, before the EMN was issued. First run: no alert.new events.
    s1 = run(data, hist, now=datetime(2026, 12, 6, 22, 0, tzinfo=UTC), force=True, http=FakeHttp())
    assert s1["failed"] == []
    ov = json.loads((data / "overview.json").read_text())
    assert {t["id"] for t in ov["themes"]} >= {"electricity", "gas", "water", "weather"}
    assert next(t for t in ov["themes"] if t["id"] == "electricity")["assessment"]["status"] == "normal"
    assert all(h["state"] == "fresh" for h in ov["health"])

    # Run 2: 08:30 on 7 Dec, EMN in force.
    run(data, hist, now=datetime(2026, 12, 7, 8, 30, tzinfo=UTC), force=True, http=FakeHttp())
    elec = json.loads((data / "themes" / "electricity.json").read_text())
    assert elec["assessment"]["status"] == "stressed"
    assert elec["assessment"]["triggeredByAlerts"]
    emn = next(a for a in elec["alerts"] if a["type"] == "Electricity Margin Notice")
    assert emn["rawRef"].startswith("history/_raw/elexon/")
    assert (hist / emn["rawRef"]).exists()
    kinds = [e["kind"] for e in json.loads((data / "events.json").read_text())["events"]]
    assert "alert.new" in kinds and "status.change" in kinds

    # Run 3: Elexon fails. The last good EMN stays, marked stale, and a failure event is logged.
    run(data, hist, now=datetime(2026, 12, 7, 8, 50, tzinfo=UTC), force=True, http=FakeHttp(fail={"elexon"}))
    elec = json.loads((data / "themes" / "electricity.json").read_text())
    assert elec["assessment"]["status"] == "stressed" and elec["assessment"]["stale"] is True
    src = next(s for s in elec["sources"] if s["id"] == "elexon")
    assert src["state"] == "failed" and "simulated failure" in src["lastError"]

    # Run 4: next day, 11:40 UTC: recovered, EMN cancelled -> alert.end, status back to normal, compaction runs.
    run(data, hist, now=datetime(2026, 12, 8, 0, 10, tzinfo=UTC), force=True, http=FakeHttp())
    elec = json.loads((data / "themes" / "electricity.json").read_text())
    assert elec["assessment"]["status"] == "normal"
    kinds = [e["kind"] for e in json.loads((data / "events.json").read_text())["events"]]
    assert {"alert.end", "source.failure", "source.recovery"} <= set(kinds)

    # History: staged days before 8 Dec were compacted into monthly partitions.
    part = hist / "history" / "elec.gen.wind" / "2026" / "12.parquet"
    assert part.exists()
    df = pl.read_parquet(part)
    assert df.height == df.unique(subset=["indicator", "geography", "time"]).height
    assert not (hist / "history" / "_staging" / "2026-12-07").exists()
    cov = json.loads((hist / "history" / "_coverage.json").read_text())
    assert "elec.gen.wind" in cov
    lines = (hist / "history" / "_events" / "2026" / "12.jsonl").read_text().splitlines()
    assert all(json.loads(x)["kind"] for x in lines)


def test_cadence_skips_sources_that_are_not_due(tmp_path: Path):
    data = tmp_path / "data"
    run(data, None, now=datetime(2026, 12, 7, 9, 0, tzinfo=UTC), http=FakeHttp())
    s = run(data, None, now=datetime(2026, 12, 7, 9, 15, tzinfo=UTC), http=FakeHttp())
    assert "elexon" in s["ran"] and "boe" not in s["ran"] and "desnz_fuel" not in s["ran"]


@pytest.mark.parametrize("theme", ["electricity", "gas", "water", "weather", "rail", "fuel", "economy"])
def test_every_theme_has_status_reason_and_sources(tmp_path: Path, theme: str):
    data = tmp_path / "data"
    run(data, None, now=datetime(2026, 12, 7, 19, 30, tzinfo=UTC), force=True, http=FakeHttp())
    page = json.loads((data / "themes" / f"{theme}.json").read_text())
    assert page["assessment"]["reason"]
    assert page["sources"] and all(s["attribution"] for s in page["sources"])
    for ind in page["indicators"]:
        if ind["kind"] == "value":
            assert ind.get("value") is not None, ind["id"]
            assert ind["source"]["url"].startswith("https://"), ind["id"]


def test_site_navigation_links_every_theme():
    import re
    src = (Path(__file__).parents[1] / "site/src/lib/layout.ts").read_text()
    nav = re.search(r"THEME_NAV[^=]*=\s*\[(.*?)\];", src, re.S).group(1)
    ids = re.findall(r'\["([a-z_]+)",', nav)
    assert ids == [t.id for t in themes()]

