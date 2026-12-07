"""One collection run.

    python -m pipeline.run --data out/data --history out/history

- Calls each adapter whose cadence is due (or the ones named with --only / --force).
- Fails soft: if an adapter fails, its last good values and alerts stay, marked stale.
- Diffs official alerts and statuses against the last run and writes events.
- Writes snapshot JSON for the site to --data, and observations, events and raw alert
  payloads to --history (if given).

State between runs lives in <data>/state/. The data branch keeps only its latest commit.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path

from fetchers.base import Adapter, FetchResult
from fetchers.registry import ADAPTERS, BY_ID
from pipeline.baselines import baseline_for
from pipeline.baselines import compute as compute_baselines
from pipeline.config import indicators_by_id, rules, themes
from pipeline.history import History
from pipeline.http import Http
from pipeline.models import STATUS_ORDER, Event, Observation, OfficialAlert
from pipeline.rules import Context, assess_all
from pipeline.timeutil import as_utc, iso, utcnow

EVENTS_KEEP_DAYS = 7
SCHEMA_VERSION = 1


# ---------------------------------------------------------------- state helpers
def _load(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def _save(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True, default=str))


def _dt(s: str | None) -> datetime | None:
    return as_utc(datetime.fromisoformat(s.replace("Z", "+00:00"))) if s else None


def _key(o: Observation) -> str:
    return f"{o.indicator}|{o.geography}"


class State:
    def __init__(self, data_dir: Path):
        self.dir = data_dir / "state"
        self.sources: dict = _load(self.dir / "sources.json", {})
        self.latest: dict = _load(self.dir / "latest.json", {})
        self.series: dict = _load(self.dir / "series.json", {})
        self.alerts: dict = _load(self.dir / "alerts.json", {})
        self.extras: dict = _load(self.dir / "extras.json", {})
        self.assessments: dict = _load(self.dir / "assessments.json", {})
        self.events: list = _load(self.dir / "events_recent.json", [])
        self.raw_index: dict = _load(self.dir / "raw_index.json", {})
        self.meta: dict = _load(self.dir / "meta.json", {})
        # indicator -> {"method", "years", "weeks": [...]}, written by the daily baselines step
        self.baselines: dict = _load(self.dir / "baselines.json", {})

    def save(self) -> None:
        for name in ("sources", "latest", "series", "alerts", "extras", "assessments", "raw_index", "meta",
                     "baselines"):
            _save(self.dir / f"{name}.json", getattr(self, name))
        _save(self.dir / "events_recent.json", self.events)


# ---------------------------------------------------------------- scheduling
def due(adapter: Adapter, src_state: dict, now: datetime) -> bool:
    last = _dt(src_state.get("lastAttempt"))
    if last is None:
        return True
    # Two minutes of tolerance, because scheduled runs start late.
    return now - last >= timedelta(minutes=adapter.cadence_minutes) - timedelta(minutes=2)


def source_state(adapter: Adapter, s: dict, now: datetime) -> str:
    last_ok = _dt(s.get("lastSuccess"))
    if s.get("lastError") and (last_ok is None or _dt(s.get("lastAttempt")) > last_ok):
        return "failed"
    if last_ok is None:
        return "never"
    if now - last_ok > timedelta(minutes=adapter.stale_after_minutes):
        return "stale"
    return "fresh"


# ---------------------------------------------------------------- the run
def collect(state: State, now: datetime, selected: list[Adapter], http: Http, history: History | None,
            events: list[Event]) -> list[Observation]:
    new_obs: list[Observation] = []
    inds = indicators_by_id()
    for ad in selected:
        s = state.sources.setdefault(ad.id, {})
        first_success = s.get("lastSuccess") is None
        s["lastAttempt"] = iso(now)
        since = _dt(s.get("lastSuccess"))
        since = since - timedelta(hours=1) if since else None
        n_req = len(http.requested)
        try:
            res: FetchResult = ad.fetch(http, now, since)
        except Exception as e:  # noqa: BLE001 - fail soft: one source must not stop the run
            s["lastError"] = f"{type(e).__name__}: {e}"[:500]
            s["consecutiveFailures"] = int(s.get("consecutiveFailures", 0)) + 1
            print(f"[{ad.id}] FAILED: {s['lastError']}", file=sys.stderr)
            traceback.print_exc(limit=3, file=sys.stderr)
            if s["consecutiveFailures"] == 1:
                events.append(Event(time=now, kind="source.failure", subject=ad.id,
                                    title=f"{ad.publisher} feed failed. Last good data is kept and marked stale.",
                                    detail={"error": s["lastError"]}))
            continue
        if s.get("consecutiveFailures"):
            events.append(Event(time=now, kind="source.recovery", subject=ad.id,
                                title=f"{ad.publisher} feed is working again.",
                                detail={"failures": s["consecutiveFailures"]}))
        s.update({"lastSuccess": iso(now), "lastError": None, "consecutiveFailures": 0,
                  "requests": http.requested[n_req:][-12:], "observations": len(res.observations)})

        # Observations: latest value, rolling series, and new rows for history.
        stored_upto = s.setdefault("storedUpTo", {})
        for o in res.observations:
            k = _key(o)
            cur = state.latest.get(k)
            if cur is None or _dt(cur["time"]) <= o.time:
                state.latest[k] = o.dump()
            if stored_upto.get(k) is None or _dt(stored_upto[k]) < o.time:
                new_obs.append(o)
            ind = inds.get(o.indicator)
            if ind and ind.series_hours and not isinstance(o.value, str):
                ser = state.series.setdefault(k, [])
                ser.append([iso(o.time), o.value])
        for o in new_obs:
            if o.source.id.split(".")[0] == ad.id:
                k = _key(o)
                if stored_upto.get(k) is None or _dt(stored_upto[k]) < o.time:
                    stored_upto[k] = iso(o.time)
        if res.extras:
            state.extras[ad.id] = {**res.extras, "fetchedAt": iso(now)}

        # Official alerts: diff with the last good set from this adapter.
        if res.alerts is not None:
            prev = {a["id"]: a for a in state.alerts.get(ad.id, [])}
            cur_list = []
            for a in res.alerts:
                raw = res.raw_alerts.get(a.id)
                if raw is not None and history is not None:
                    h = hashlib.sha256(raw).hexdigest()[:12]
                    idx = f"{a.id}#{h}"
                    if idx not in state.raw_index:
                        state.raw_index[idx] = history.store_raw(ad.id, a.id, raw, now)
                    a.raw_ref = state.raw_index[idx]
                elif a.id in prev:
                    a.raw_ref = prev[a.id].get("rawRef", "")
                d = a.dump()
                cur_list.append(d)
                p = prev.get(a.id)
                if p is None and not first_success:
                    events.append(Event(time=now, kind="alert.new", issuer=a.issuer, subject=a.id,
                                        title=f"{a.issuer}: {a.level}. {a.issuer_text}"[:300],
                                        detail={"type": a.type, "level": a.level, "areas": a.areas[:5],
                                                "sourceUrl": a.source_url, "rawRef": a.raw_ref}))
                elif p is not None and any(p.get(f) != d.get(f) for f in ("level", "issuerText", "validTo")):
                    events.append(Event(time=now, kind="alert.update", issuer=a.issuer, subject=a.id,
                                        title=f"{a.issuer} updated: {a.level}. {a.issuer_text}"[:300],
                                        detail={"from": p.get("level"), "to": a.level, "sourceUrl": a.source_url,
                                                "rawRef": a.raw_ref}))
            cur_ids = {a.id for a in res.alerts}
            for aid, p in prev.items():
                if aid not in cur_ids:
                    events.append(Event(time=now, kind="alert.end", issuer=p["issuer"], subject=aid,
                                        title=f"{p['issuer']}: {p['level']} ended or was removed. {p['issuerText']}"[:300],
                                        detail={"type": p["type"], "level": p["level"], "sourceUrl": p["sourceUrl"]}))
            state.alerts[ad.id] = cur_list
    return new_obs


def trim_series(state: State, now: datetime) -> None:
    inds = indicators_by_id()
    for k in list(state.series):
        ind = inds.get(k.split("|")[0])
        if not ind or not ind.series_hours:
            del state.series[k]
            continue
        cutoff = iso(now - timedelta(hours=ind.series_hours))
        pts = {t: v for t, v in state.series[k] if t >= cutoff}
        state.series[k] = [[t, pts[t]] for t in sorted(pts)]


def active_alerts(state: State) -> list[OfficialAlert]:
    return [OfficialAlert.model_validate(a) for lst in state.alerts.values() for a in lst]


def refresh_baselines(state: State, history: History, data_dir: Path, now: datetime) -> None:
    """Once a day, and after each backfill, recompute baselines and the history summaries."""
    last = state.meta.get("baselines", {})
    backfills = history.backfill_log()
    newest_backfill = max((b["at"] for b in backfills), default="")
    if last.get("day") == now.date().isoformat() and last.get("time", "") >= newest_backfill:
        return
    summaries = compute_baselines(history, data_dir, now)
    state.baselines = {k: v["baseline"] for k, v in summaries.items()}
    state.meta["baselines"] = {"day": now.date().isoformat(), "time": iso(now), "indicators": len(summaries)}


def build_context(state: State, now: datetime, history: History | None) -> Context:
    latest = {}
    for d in state.latest.values():
        o = Observation.model_validate(d)
        latest[(o.indicator, o.geography)] = o
    stale = {a.id for a in ADAPTERS if source_state(a, state.sources.get(a.id, {}), now) in ("stale", "failed", "never")}
    issuer_sources: dict[str, set[str]] = {}
    for a in ADAPTERS:
        for i in a.issuers:
            issuer_sources.setdefault(i, set()).add(a.id)
    coverage = history.coverage() if history else {}
    return Context(
        now=now, latest=latest, alerts=active_alerts(state), stale_sources=stale,
        third_party_sources={a.id for a in ADAPTERS if not a.official},
        baselines={k: b for k, s in state.baselines.items() if (b := baseline_for({"baseline": s}, now))},
        history_start={k: v["first"][:10] for k, v in coverage.items()} | {
            k: v for k, v in state.meta.get("firstSeen", {}).items()},
        issuer_sources=issuer_sources,
    )


def status_events(state: State, assessments: dict, now: datetime) -> list[Event]:
    out = []
    for k, a in assessments.items():
        prev = state.assessments.get(k)
        if prev is None or prev["status"] == a.status:
            continue
        theme = k.split(":", 1)[1] if k.startswith("theme:") else None
        label = next((t.title for t in themes() if t.id == theme), None) if theme else indicators_by_id()[k].label
        direction = "up" if STATUS_ORDER[a.status] > STATUS_ORDER[prev["status"]] else "down"
        out.append(Event(time=now, kind="status.change", theme=theme, subject=k,
                         title=f"{label}: {prev['status']} to {a.status}. {a.reason}"[:300],
                         detail={"from": prev["status"], "to": a.status, "direction": direction,
                                 "ruleId": a.rule_id, "reason": a.reason}))
    return out


def health_entries(state: State, now: datetime) -> list[dict]:
    out = []
    for a in ADAPTERS:
        s = state.sources.get(a.id, {})
        out.append({
            "id": a.id, "publisher": a.publisher, "official": a.official, "licence": a.licence,
            "attribution": a.attribution, "themes": list(a.themes), "cadenceMinutes": a.cadence_minutes,
            "staleAfterMinutes": a.stale_after_minutes, "state": source_state(a, s, now),
            "lastAttempt": s.get("lastAttempt"), "lastSuccess": s.get("lastSuccess"),
            "lastError": s.get("lastError"), "consecutiveFailures": s.get("consecutiveFailures", 0),
            "requests": s.get("requests", []),
        })
    return out


def indicator_payload(ind, state: State, alerts: list[OfficialAlert], assessments: dict, health: dict) -> dict:
    d = ind.public()
    if ind.kind == "alerts":
        from pipeline.rules import matching_alerts
        found = matching_alerts(alerts, ind.alerts)
        d.update({"value": len(found), "unit": "in force", "alertIds": [a.id for a in found]})
        srcs = [health[s] for s in health if ind.alerts.get("issuer") in BY_ID[s].issuers]
        if srcs:
            d["stale"] = any(h["state"] != "fresh" for h in srcs)
            d["fetchedAt"] = min((h["lastSuccess"] for h in srcs if h["lastSuccess"]), default=None)
            d["sourceIds"] = [h["id"] for h in srcs]
    else:
        geo = ind.geography
        obs_key = f"{ind.id}|{geo}" if geo else f"{ind.id}|GB"
        if obs_key not in state.latest:
            obs_key = next((k for k in state.latest if k.split("|")[0] == ind.id), obs_key)
        o = state.latest.get(obs_key)
        if o:
            sid = o["source"]["id"].split(".")[0]
            d.update({"value": o["value"], "unit": o["unit"], "time": o["time"], "geography": o["geography"],
                      "source": o["source"], "fetchedAt": o["fetchedAt"], "sourceIds": [sid],
                      "stale": health.get(sid, {}).get("state") != "fresh"})
            if o.get("publishedAt"):
                d["publishedAt"] = o["publishedAt"]
        else:
            d.update({"value": None, "stale": True})
        if ind.series_hours and obs_key in state.series:
            d["series"] = state.series[obs_key]
    if ind.id in state.baselines:
        when = _dt(d.get("time")) or utcnow()
        b = baseline_for({"baseline": state.baselines[ind.id]}, when)
        d["history"] = True  # series/<id>.json exists
        if b:
            d["baseline"] = b.dump() | {"week": when.isocalendar().week}
    if ind.id in assessments:
        d["assessment"] = assessments[ind.id].dump()
    return d


def write_snapshots(data_dir: Path, state: State, assessments: dict, now: datetime, run_id: str) -> None:
    health_list = health_entries(state, now)
    health = {h["id"]: h for h in health_list}
    alerts = active_alerts(state)
    all_rules = [r.public() | {"indicator": r.indicator} for r in rules()]
    themes_out = []
    for t in themes():
        inds = [indicator_payload(i, state, alerts, assessments, health) for i in t.indicators]
        src_ids = [a.id for a in ADAPTERS if t.id in a.themes]
        issuers = {i.alerts.get("issuer") for i in t.indicators if i.kind == "alerts"}
        theme_alerts = [a.dump() for a in alerts if a.issuer in issuers]
        page = {
            "schema": SCHEMA_VERSION, "id": t.id, "title": t.title, "icon": t.icon, "scope": t.scope,
            "generatedAt": iso(now), "assessment": assessments[f"theme:{t.id}"].dump(),
            "indicators": inds, "alerts": theme_alerts,
            "extras": {sid: state.extras.get(sid) for sid in src_ids if state.extras.get(sid)},
            "sources": [health[s] for s in src_ids],
            "rules": [r for r in all_rules if r["indicator"] in {i.id for i in t.indicators}],
        }
        _save(data_dir / "themes" / f"{t.id}.json", page)
        head = next((i for i in inds if i["id"] == t.headline), inds[0])
        themes_out.append({"id": t.id, "title": t.title, "icon": t.icon, "scope": t.scope, "page": t.page,
                           "assessment": page["assessment"], "headline": head,
                           "sourceIds": src_ids})
    cutoff = iso(now - timedelta(hours=24))
    counts: dict[str, int] = {}
    for t in themes_out:
        counts[t["assessment"]["status"]] = counts.get(t["assessment"]["status"], 0) + 1
    overview = {
        "schema": SCHEMA_VERSION, "generatedAt": iso(now), "runId": run_id,
        "themes": themes_out, "statusCounts": counts,
        "alerts": [a.dump() for a in alerts],
        "changes": [e for e in state.events if e["time"] >= cutoff],
        "health": health_list,
        "map": {
            "weather": (state.extras.get("met_office_warnings") or {}).get("mapRegions", {}),
            "health": (state.extras.get("ukhsa_weather_health") or {}).get("regions", {}),
        },
    }
    _save(data_dir / "overview.json", overview)
    _save(data_dir / "events.json", {"generatedAt": iso(now), "events": state.events})
    _save(data_dir / "health.json", {"generatedAt": iso(now), "sources": health_list})
    _save(data_dir / "rules.json", {"generatedAt": iso(now), "rules": all_rules})


def run(data_dir: Path, history_dir: Path | None, now: datetime | None = None, only: list[str] | None = None,
        force: bool = False, http: Http | None = None) -> dict:
    now = now or utcnow()
    run_id = now.strftime("%Y%m%dT%H%M%SZ")
    state = State(data_dir)
    history = History(history_dir) if history_dir else None
    http = http or Http()
    selected = [BY_ID[i] for i in only] if only else [
        a for a in ADAPTERS if force or due(a, state.sources.get(a.id, {}), now)]
    events: list[Event] = []
    try:
        new_obs = collect(state, now, selected, http, history, events)
    finally:
        http.close()
    first_seen = state.meta.setdefault("firstSeen", {})
    for o in new_obs:
        first_seen.setdefault(o.indicator, iso(o.time)[:10])
    trim_series(state, now)
    if history:
        merged = history.compact(now)
        if merged:
            state.meta["lastCompaction"] = {"time": iso(now), "days": merged}
        refresh_baselines(state, history, data_dir, now)
    ctx = build_context(state, now, history)
    assessments = assess_all(ctx, state.assessments)
    events += status_events(state, assessments, now)
    state.assessments = {k: {"status": a.status, "since": iso(a.since), "previousStatus": a.previous_status}
                         for k, a in assessments.items()}
    ev_dicts = [e.dump() for e in events]
    keep = iso(now - timedelta(days=EVENTS_KEEP_DAYS))
    state.events = sorted([e for e in state.events if e["time"] >= keep] + ev_dicts, key=lambda e: e["time"],
                          reverse=True)
    state.meta.update({"lastRun": iso(now), "runId": run_id, "ran": [a.id for a in selected]})
    if history:
        history.stage(new_obs, run_id, now)
        history.append_events(events)
    write_snapshots(data_dir, state, assessments, now, run_id)
    state.save()
    summary = {"runId": run_id, "ran": [a.id for a in selected], "newObservations": len(new_obs),
               "events": len(events), "failed": [a.id for a in selected if state.sources[a.id].get("lastError")]}
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True, help="data branch checkout (snapshots and state)")
    ap.add_argument("--history", type=Path, help="history branch checkout (Parquet, events, raw payloads)")
    ap.add_argument("--only", nargs="*", help="adapter ids to run, whatever their cadence")
    ap.add_argument("--force", action="store_true", help="run every adapter now")
    args = ap.parse_args(argv)
    summary = run(args.data, args.history, only=args.only, force=args.force)
    print(json.dumps(summary, indent=1))
    # A run with failed sources still succeeds: the snapshot records the failure (fail soft).
    return 0


if __name__ == "__main__":
    sys.exit(main())
