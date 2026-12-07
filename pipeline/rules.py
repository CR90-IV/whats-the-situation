"""Rules engine. Turns observations and official alerts into Assessments.

It reads config/rules.yaml. It does not use eval: each condition type is a small, named function.
Every Assessment carries the rule, its inputs, and notes on confidence, for the "Why?" panel.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pipeline.config import Indicator, Rule, indicators_by_id, rules, themes
from pipeline.models import STATUS_ORDER, Assessment, Baseline, Input, Observation, OfficialAlert

OPS = {
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}
LEVEL_WORD = {"normal": "Normal", "watch": "Watch", "stressed": "Stressed", "critical": "Critical", "unknown": "Unknown"}


@dataclass
class Context:
    now: datetime
    latest: dict[tuple[str, str], Observation]  # (indicator, geography) -> newest observation
    alerts: list[OfficialAlert]  # active official alerts (including last-good copies of failed sources)
    stale_sources: set[str]  # adapter ids that are stale or failed
    third_party_sources: set[str]
    baselines: dict[str, Baseline]  # indicator -> baseline for this time of year
    history_start: dict[str, str]  # indicator -> first date in history, for notes
    issuer_sources: dict[str, set[str]]  # alert issuer -> adapter ids that report its alerts


@dataclass
class Outcome:
    rule: Rule
    checked: bool
    fired: bool
    inputs: list[Input]
    threshold: str | None = None
    baseline: Baseline | None = None
    alert_ids: list[str] | None = None
    note: str | None = None
    summary: str = ""


def _fmt(v: float | str, unit: str = "") -> str:
    if isinstance(v, str):
        return v
    s = f"{v:,.0f}" if abs(v) >= 100 or float(v).is_integer() else f"{v:,.3g}"
    return f"{s} {unit}".strip() if unit and unit not in ("count",) else s


def _source_id(obs: Observation) -> str:
    return obs.source.id.split(".")[0]


def matching_alerts(alerts: list[OfficialAlert], spec: dict) -> list[OfficialAlert]:
    out = []
    for a in alerts:
        if a.issuer != spec["issuer"]:
            continue
        if spec.get("types") and a.type not in spec["types"]:
            continue
        if spec.get("levels") and a.level not in spec["levels"]:
            continue
        if spec.get("exclude_levels") and a.level in spec["exclude_levels"]:
            continue
        out.append(a)
    return out


def _latest_for(ctx: Context, ind: Indicator, geography: str | None) -> Observation | None:
    geo = geography or ind.geography
    if geo:
        return ctx.latest.get((ind.id, geo))
    return ctx.latest.get((ind.id, "GB")) or next(
        (o for (i, _), o in ctx.latest.items() if i == ind.id), None)


def evaluate(rule: Rule, ind: Indicator, ctx: Context) -> Outcome:
    c = rule.condition
    kind = c["type"]
    if kind == "alert_active":
        found = matching_alerts(ctx.alerts, c)
        need = int(c.get("min_count", 1))
        inputs = [Input(name=f"{a.issuer}: {a.type}", value=a.level, unit="issuer level", observed_at=a.issued_at,
                        source=a.source_url, fetched_at=a.fetched_at) for a in found]
        what = ", ".join(c.get("types") or c.get("levels") or ["any"])
        if not found:
            inputs = [Input(name=f"Active {c['issuer']} alerts matching ({what})", value=0, unit="count",
                            observed_at=ctx.now, source="official alerts in force")]
        return Outcome(rule, True, len(found) >= need, inputs, threshold=f"{need} or more in force",
                       alert_ids=[a.id for a in found],
                       summary=f"{len(found)} {c['issuer']} alert{'s' if len(found) != 1 else ''} matching ({what}) in force")
    if kind == "threshold":
        obs = _latest_for(ctx, ind, c.get("geography"))
        if obs is None:
            return Outcome(rule, False, False, [], note=f"Rule {rule.ref} not checked: no data for {ind.label}.")
        v = float(obs.value)
        inp = Input(name=ind.label, value=obs.value, unit=obs.unit, observed_at=obs.time, source=obs.source.url,
                    fetched_at=obs.fetched_at)
        thr = f"{c['op']} {_fmt(c['value'], obs.unit)}"
        return Outcome(rule, True, OPS[c["op"]](v, float(c["value"])), [inp], threshold=thr,
                       summary=f"{ind.label} is {_fmt(obs.value, obs.unit)}")
    if kind == "baseline":
        obs = _latest_for(ctx, ind, c.get("geography"))
        base = ctx.baselines.get(ind.id)
        if obs is None:
            return Outcome(rule, False, False, [], note=f"Rule {rule.ref} not checked: no data for {ind.label}.")
        inp = Input(name=ind.label, value=obs.value, unit=obs.unit, observed_at=obs.time, source=obs.source.url,
                    fetched_at=obs.fetched_at)
        pct = c["percentile"]
        ref = getattr(base, pct, None) if base else None
        if base is None or ref is None:
            started = ctx.history_start.get(ind.id)
            since = f" Collection started {started}." if started else ""
            return Outcome(rule, False, False, [inp], note=(
                f"Rule {rule.ref} not checked: no baseline yet. A baseline needs 3 or more years of history.{since}"))
        if base.provisional and rule.level in ("stressed", "critical"):
            return Outcome(rule, False, False, [inp], baseline=base, note=(
                f"Rule {rule.ref} not checked: the baseline is provisional ({base.years}). "
                "Stressed and Critical rules need 3 or more years."))
        note = f"Baseline for rule {rule.ref} is provisional ({base.years})." if base.provisional else None
        mult = float(c.get("multiplier", 1))
        limit = ref * mult
        thr = f"{c['op']} {'' if mult == 1 else f'{mult:g} × '}{pct} ({_fmt(limit, obs.unit)})"
        return Outcome(rule, True, OPS[c["op"]](float(obs.value), limit), [inp], threshold=thr, baseline=base,
                       note=note, summary=f"{ind.label} is {_fmt(obs.value, obs.unit)}")
    raise ValueError(f"Unknown condition type: {kind}")


def assess_indicator(ind: Indicator, ind_rules: list[Rule], ctx: Context,
                     previous: dict | None) -> Assessment:
    outcomes = [evaluate(r, ind, ctx) for r in ind_rules]
    fired = [o for o in outcomes if o.fired]
    checked = [o for o in outcomes if o.checked]
    notes = [o.note for o in outcomes if o.note]

    # Which adapters fed this indicator.
    used_sources: set[str] = set()
    obs = _latest_for(ctx, ind, None)
    if obs is not None:
        used_sources.add(_source_id(obs))
    for o in outcomes:
        if o.rule.condition["type"] == "alert_active":
            used_sources |= ctx.issuer_sources.get(o.rule.condition["issuer"], set())
    if ind.kind == "alerts":
        used_sources |= ctx.issuer_sources.get(ind.alerts.get("issuer", ""), set())
    stale = any(s in ctx.stale_sources for s in used_sources)
    if stale:
        notes.append("Some inputs are stale: the last fetch failed or is late. The last good values are used.")
    if any(s in ctx.third_party_sources for s in used_sources):
        notes.append("Uses third-party data (not from the responsible body).")

    if fired:
        top = max(fired, key=lambda o: STATUS_ORDER[o.rule.level])
        status = top.rule.level
        main = top
        reason = f"{LEVEL_WORD[status]}: {top.summary} (rule {top.rule.id} v{top.rule.version})."
    elif checked:
        status = "normal"
        main = checked[0]
        reason = f"Normal: no rule fired. {len(checked)} of {len(outcomes)} rules checked."
    else:
        status = "unknown"
        main = outcomes[0] if outcomes else None
        reason = "Unknown: no rule could be checked."

    rule_text = main.rule.plain_text if fired else "No rule fired. " + " ".join(
        f"[{o.rule.id} v{o.rule.version}] {o.rule.plain_text}" for o in outcomes)
    prev_status = previous.get("status") if previous else None
    since = previous["since"] if previous and prev_status == status else ctx.now
    return Assessment(
        indicator=ind.id,
        status=status,
        rule_id=f"{main.rule.id}.v{main.rule.version}" if (fired and main) else "none",
        rule_text=rule_text,
        inputs=[i for o in (fired or checked or outcomes) for i in o.inputs],
        threshold=main.threshold if (fired and main) else None,
        baseline=main.baseline if main else None,
        triggered_by_alerts=sorted({a for o in fired for a in (o.alert_ids or [])}),
        reason=reason,
        since=since,
        previous_status=(previous.get("previousStatus") if prev_status == status else prev_status) if previous else None,
        stale=stale,
        confidence_notes=notes,
        rules_checked=[f"{o.rule.id}.v{o.rule.version}" for o in outcomes],
    )


def assess_all(ctx: Context, previous: dict[str, dict]) -> dict[str, Assessment]:
    """Return assessments for each indicator that has rules, and for each theme (key 'theme:<id>')."""
    by_ind: dict[str, list[Rule]] = {}
    for r in rules():
        by_ind.setdefault(r.indicator, []).append(r)
    inds = indicators_by_id()
    missing = set(by_ind) - set(inds)
    if missing:
        raise ValueError(f"Rules refer to unknown indicators: {missing}")
    out: dict[str, Assessment] = {}
    for iid, rs in by_ind.items():
        out[iid] = assess_indicator(inds[iid], rs, ctx, previous.get(iid))
    for t in themes():
        members = [out[i.id] for i in t.indicators if i.id in out]
        key = f"theme:{t.id}"
        prev = previous.get(key)
        if not members:
            out[key] = Assessment(indicator=key, status="unknown", rule_id="none", rule_text="No rules for this theme yet.",
                                  reason="Not assessed: no rules for this theme yet.",
                                  since=prev["since"] if prev and prev.get("status") == "unknown" else ctx.now)
            continue
        top = max(members, key=lambda a: STATUS_ORDER[a.status])
        label = inds[top.indicator].label
        status = top.status
        since = prev["since"] if prev and prev.get("status") == status else ctx.now
        out[key] = Assessment(
            indicator=key, status=status, rule_id=top.rule_id,
            rule_text=f"Theme status is the highest status of its indicators. Set by: {label}.",
            inputs=top.inputs, threshold=top.threshold, baseline=top.baseline,
            triggered_by_alerts=top.triggered_by_alerts,
            reason=f"Set by {label}. {top.reason}", since=since,
            previous_status=(prev.get("status") if prev and prev.get("status") != status
                             else (prev or {}).get("previousStatus")),
            stale=any(m.stale for m in members),
            confidence_notes=sorted({n for m in members for n in m.confidence_notes}),
            rules_checked=[r for m in members for r in m.rules_checked],
        )
    return out
