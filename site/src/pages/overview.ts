import "../styles/tokens.css";
import "../styles/bundle.css";
import "../styles/app.css";
import { direction, sparkline } from "../lib/chart";
import { ago, dateTime, esc, power, time } from "../lib/format";
import { fail, load, setUpdated, shell } from "../lib/layout";
import { situationMap } from "../lib/map";
import type { EventView, Overview, RuleView, Status, ThemeSummary } from "../lib/types";
import {
  dataAge, derived, icon, ISSUER_ICON, LEVEL, levelTag, officialAlertRow, ORDER, rulesForAlert, stateWords, tag,
  whyPanel, cadenceText,
} from "../lib/ui";

const main = shell({ current: "Overview", product: "Overview" });

function headlineText(t: ThemeSummary): string {
  const h = t.headline;
  if (h.value === null || h.value === undefined) return "No data";
  if (h.kind === "alerts") return String(h.value);
  return typeof h.value === "number" ? power(h.value, h.unit) : String(h.value);
}

function themeHref(t: ThemeSummary): string {
  return `./theme.html?t=${encodeURIComponent(t.id)}`;
}

function eventIcon(e: EventView): string {
  if (e.kind === "status.change") return (e.detail as any).direction === "up" ? "up" : "down";
  if (e.kind.startsWith("source.")) return e.kind === "source.failure" ? "alert" : "check";
  return ISSUER_ICON[e.issuer ?? ""] ?? "level";
}

function changeList(events: EventView[]): string {
  if (!events.length) return `<div class="w-chg">${icon("level")}<div><b>All systems:</b> no change in the last 24 hours.</div></div>`;
  const top = events.slice(0, 6).map((e) => {
    const who = e.kind === "status.change" ? "Derived status" : e.kind.startsWith("source.") ? "Data source" : "Official alert";
    return `<div class="w-chg">${icon(eventIcon(e))}<div><b>${esc(time(e.time))} ${esc(who)}:</b> ${esc(e.title)} <a class="w-link" style="color:inherit" href="./log.html#${encodeURIComponent(e.time + e.subject)}">Log</a></div></div>`;
  }).join("");
  const more = events.length > 6 ? `<div class="w-chg">${icon("level")}<div><b>${events.length - 6} more:</b> <a class="w-link" style="color:inherit" href="./log.html">see the events log</a>.</div></div>` : "";
  return top + more;
}

function hero(ov: Overview): string {
  const ranked = [...ov.themes].sort((a, b) => ORDER[b.assessment.status] - ORDER[a.assessment.status]);
  const top = ranked[0];
  const st = top.assessment.status;
  const allNormal = ORDER[st] <= 0;
  const name = allNormal ? "No system above Normal" : top.title;
  const sub = allNormal
    ? `${ov.themes.filter((t) => t.assessment.status === "normal").length} of ${ov.themes.length} systems are Normal. The rest have no rules yet or no data.`
    : `${esc(top.scope)}. ${esc(top.assessment.reason)}`;
  const counts = (["critical", "stressed", "watch", "normal", "unknown"] as Status[])
    .filter((s) => ov.statusCounts[s])
    .map((s) => levelTag(s, { text: `${ov.statusCounts[s]} ${s === "unknown" ? "not assessed" : LEVEL[s].word.toLowerCase()}` })).join("");
  return `<div class="w-band"><div class="w-band__in page-band">
<div class="hero-top"><div><div class="w-label">Highest derived status now</div>
<div class="w-row" style="margin-top:8px;gap:10px 18px"><h1 class="hero-name">${esc(name)}</h1>${allNormal ? levelTag("normal", { size: "l" }) : levelTag(st, { size: "l", text: `${LEVEL[st].word} since ${time(top.assessment.since)}` })}${tag("Derived", "neutral")}</div>
<div style="margin-top:10px">${sub}</div>
${allNormal ? "" : `<div style="margin-top:6px"><a class="w-link" style="color:inherit" href="${themeHref(top)}">Go to ${esc(top.title.toLowerCase())}</a></div>`}</div>
<div><div class="w-label" style="margin-bottom:8px">Changes in the last 24 hours</div>${changeList(ov.changes.filter((e) => e.kind !== "status.change" || e.subject.startsWith("theme:")))}</div></div>
<div class="hero-foot"><div class="w-row" style="gap:8px">${counts}</div><div>${dataAge(ov.health)}</div></div>
</div></div>`;
}

function alertCard(t: ThemeSummary, ov: Overview, rules: RuleView[]): string {
  const a = t.assessment;
  const card = a.status === "critical" ? "w-card--critical" : "w-card--serious";
  const h = t.headline;
  const dir = h.kind === "value" ? direction(h.series, h.unit, h.decimals) : null;
  const rank = (x: (typeof ov.alerts)[number]) => Math.max(-1, ...rulesForAlert(x, rules).map((r) => ORDER[r.level]));
  const trig = ov.alerts.filter((x) => a.triggeredByAlerts.includes(x.id)).sort((x, y) => rank(y) - rank(x));
  return `<article class="w-card ${card} w-alert">
<div class="w-alert__head">${icon(t.icon)}<div><a class="w-alert__name w-link" href="${themeHref(t)}">${esc(t.title)}</a><div class="w-s w-muted">${esc(t.scope)}</div></div></div>
<div class="w-row">${derived(a)}</div>
${trig.length ? `<div><div class="w-alert__n">${trig.length}</div><div class="w-s"><b>${esc(trig[0].type)}${trig.length > 1 ? " and others" : ""} in force</b></div><div class="w-s">${esc(trig[0].issuer)}: ${esc(trig[0].issuerText)}</div></div>`
  : `<div><div class="w-alert__n">${esc(headlineText(t))}</div><div class="w-s"><b>${esc(h.label)}</b></div>${dir ? `<div class="w-stat__c">${icon(dir.icon, "s")}${esc(dir.text)}</div>` : ""}</div>`}
<div class="w-alert__next"><span>${esc(a.reason)}</span></div>
${whyPanel(a, { alerts: ov.alerts, rules, label: t.title })}
</article>`;
}

function issueRow(t: ThemeSummary, ov: Overview, rules: RuleView[]): string {
  const h = t.headline;
  const dir = h.kind === "value" ? direction(h.series, h.unit, h.decimals) : null;
  const name = `<a class="w-link w-issue__name" href="${themeHref(t)}">${esc(t.title)}</a>`;
  const stale = h.stale ? ` ${tag("Stale", "neutral")}` : "";
  return `<div class="w-issue">${icon(t.icon)}<div class="w-issue__body">
<div>${name} <span class="w-s w-muted">${esc(t.scope)}</span></div>
<div class="w-issue__sub"><span class="issue-fig">${esc(headlineText(t))}</span> <span class="w-muted">${esc(h.kind === "alerts" ? h.label : h.label.toLowerCase())}${h.time ? `, ${esc(dateTime(h.time))}` : ""}</span>${sparkline(h.series)}${stale}</div>
${dir ? `<div class="w-issue__sub w-muted">${icon(dir.icon, "s")} ${esc(dir.text)}.</div>` : ""}
<div class="w-issue__sub">${esc(t.assessment.reason)}</div>
${whyPanel(t.assessment, { alerts: ov.alerts, rules, label: t.title })}
</div>${derived(t.assessment)}</div>`;
}

function issuerToStatus(issuer: string, level: string, rules: RuleView[]): Status {
  const fake = { issuer, level, type: "" } as any;
  const r = rulesForAlert(fake, rules.filter((x) => !x.condition.types)).sort((a, b) => ORDER[b.level] - ORDER[a.level])[0];
  return r ? r.level : "normal";
}

function mapCard(ov: Overview, rules: RuleView[], layer: "weather" | "health"): string {
  const levels: Record<string, Status> = {};
  const notes: Record<string, string> = {};
  if (layer === "weather") {
    for (const [region, lv] of Object.entries(ov.map.weather ?? {})) {
      const st = lv.map((l) => issuerToStatus("Met Office", l, rules)).sort((a, b) => ORDER[b] - ORDER[a])[0];
      levels[region] = st;
      notes[region] = `Met Office ${lv.join(", ").toLowerCase()} warning${lv.length > 1 ? "s" : ""}`;
    }
  } else {
    for (const [kind, regs] of Object.entries(ov.map.health ?? {})) {
      for (const r of regs) {
        if (r.status.toLowerCase() === "green") continue;
        const name = r.name.replace("Yorkshire and The Humber", "Yorkshire and the Humber");
        const st = issuerToStatus("UKHSA", r.status, rules);
        if (!levels[name] || ORDER[st] > ORDER[levels[name]]) levels[name] = st;
        notes[name] = `${notes[name] ? notes[name] + "; " : ""}UKHSA ${r.status.toLowerCase()} ${kind}-health alert`;
      }
    }
  }
  const affected = Object.keys(levels);
  const what = layer === "weather" ? "Met Office Weather Warnings" : "UKHSA weather-health alerts (England only)";
  const finding = affected.length
    ? `Map of Great Britain. ${what}: ${affected.map((r) => `${r} is ${LEVEL[levels[r]].word}`).join(". ")}.`
    : `Map of Great Britain. No ${what} in force.`;
  return situationMap(levels, finding, notes);
}

function mapSection(ov: Overview, rules: RuleView[]): string {
  return `<div class="w-card"><h2 class="w-card__title">Where alerts are in force</h2>
<fieldset class="map-controls"><legend class="w-vh">Map layer</legend>
<label><input type="radio" name="layer" value="weather" checked> Met Office Weather Warnings</label>
<label><input type="radio" name="layer" value="health"> UKHSA weather-health alerts</label></fieldset>
<div id="map">${mapCard(ov, rules, "weather")}</div>
<div class="w-inset" style="margin-top:12px"><div class="map-key">${(["watch", "stressed", "critical"] as Status[]).map((s) => levelTag(s)).join("")}</div>
<p class="w-s" style="margin:8px 0 0">Fill is the derived level that the rules give to the issuer's level (yellow to Watch, amber to Stressed, red to Critical). The issuer's own level is in the list of official alerts. Flood warnings and power cuts are not on the map yet.</p></div>
</div>`;
}

function officialAlerts(ov: Overview, rules: RuleView[]): string {
  const issuers = ["Met Office", "Environment Agency", "NESO", "National Gas", "UKHSA"];
  const groups = issuers.map((iss) => {
    const list = ov.alerts.filter((a) => a.issuer === iss)
      .sort((a, b) => (b.issuedAt > a.issuedAt ? 1 : -1));
    if (!list.length) return "";
    return `<h3 class="w-s" style="margin:18px 0 0;font-size:19px">${esc(iss)} (${list.length})</h3>${list.slice(0, 25).map((a) => officialAlertRow(a, rules, ISSUER_ICON[iss])).join("")}${list.length > 25 ? `<p class="w-s">${list.length - 25} more on the <a href="./theme.html?t=water">theme page</a>.</p>` : ""}`;
  }).join("");
  return `<section><h2 class="w-section__title">Official alerts in force</h2>
<p class="w-s w-muted" style="margin:8px 0 0">The issuer's own name, level and words, unchanged. "Rule sets" shows the derived level that a rule gives to that alert.</p>
${groups || `<p class="empty">No official alerts in force from the Met Office, Environment Agency, NESO, National Gas or UKHSA.</p>`}</section>`;
}

function healthTable(ov: Overview): string {
  const rows = ov.health.map((h) => `<tr${h.state === "failed" ? ' class="is-critical"' : ""}><th scope="row">${esc(h.publisher)}${h.official ? "" : ` ${tag("Third party", "neutral")}`}</th><td>${stateWords(h)}</td><td>${esc(ago(h.lastSuccess))}</td><td>${esc(cadenceText(h.cadenceMinutes))}</td><td>${h.lastError ? `<span class="w-s">${esc(h.lastError.slice(0, 120))}</span>` : ""}</td></tr>`).join("");
  return `<section><h2 class="w-section__title">Data health</h2><div class="w-scroll"><table class="w-table" style="min-width:640px"><thead><tr><th scope="col">Source</th><th scope="col">State</th><th scope="col">Last success</th><th scope="col">Cadence</th><th scope="col">Last error</th></tr></thead><tbody>${rows}</tbody></table></div><p class="w-s"><a href="./sources.html">Sources, licences and request URLs</a></p></section>`;
}

async function start() {
  try {
    const [ov, rj] = await Promise.all([load<Overview>("overview.json"), load<{ rules: RuleView[] }>("rules.json")]);
    const rules = rj.rules;
    setUpdated(ov.generatedAt);
    document.title = `${ov.themes.some((t) => ORDER[t.assessment.status] >= 2) ? "Needs attention: " : ""}What’s the situation?`;
    const attention = ov.themes.filter((t) => ORDER[t.assessment.status] >= 2)
      .sort((a, b) => ORDER[b.assessment.status] - ORDER[a.assessment.status]);
    const others = ov.themes.filter((t) => ORDER[t.assessment.status] < 2)
      .sort((a, b) => ORDER[b.assessment.status] - ORDER[a.assessment.status]);
    main.innerHTML = `${hero(ov)}<div class="page">
<div class="cols"><div>${mapSection(ov, rules)}</div><div class="stack">
${attention.length ? `<section><h2 class="w-section__title">Needs attention</h2><div class="alert-grid" style="margin-top:16px">${attention.map((t) => alertCard(t, ov, rules)).join("")}</div></section>` : ""}
<section><h2 class="w-section__title">${attention.length ? "Other systems" : "All systems"}</h2>${others.map((t) => issueRow(t, ov, rules)).join("")}</section>
</div></div>
${officialAlerts(ov, rules)}
${healthTable(ov)}
</div>`;
    main.querySelectorAll<HTMLInputElement>('input[name="layer"]').forEach((el) =>
      el.addEventListener("change", () => {
        document.getElementById("map")!.innerHTML = mapCard(ov, rules, el.value as "weather" | "health");
      }));
  } catch (e) {
    fail(main, e);
  }
}

start();
