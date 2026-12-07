import "../styles/tokens.css";
import "../styles/bundle.css";
import "../styles/app.css";
import { ABOUT, CONTEXT } from "../content";
import { direction } from "../lib/chart";
import { dateTime, esc, num, power, time, withUnit } from "../lib/format";
import { chartTabs, fillHistory, usual } from "../lib/history";
import { fail, load, setUpdated, shell } from "../lib/layout";
import type { IndicatorView, SourceHealth, ThemePage } from "../lib/types";
import {
  dataAge, derived, icon, ISSUER_ICON, LEVEL, levelTag, officialAlertRow, ORDER, sourceLineFor, tag, whyPanel,
} from "../lib/ui";

const NAV_NAME: Record<string, string> = { electricity: "Electricity", gas: "Gas", water: "Water", weather: "Weather" };
const id = new URLSearchParams(location.search).get("t") ?? "electricity";
const main = shell({ current: NAV_NAME[id] ?? "", product: id.charAt(0).toUpperCase() + id.slice(1) });

function valueText(i: IndicatorView): string {
  if (i.value === null || i.value === undefined) return "No data";
  if (i.kind === "alerts") return `${i.value} in force`;
  if (typeof i.value === "number") return i.unit === "MW" ? power(i.value, i.unit) : withUnit(i.value, i.unit, i.decimals);
  return String(i.value);
}

function label(i: IndicatorView): string {
  return i.tooltip ? `<span class="ind-tip" title="${esc(i.tooltip)}">${esc(i.label)}</span>` : esc(i.label);
}

function sourceFor(i: IndicatorView, page: ThemePage): SourceHealth | undefined {
  return page.sources.find((s) => i.sourceIds?.includes(s.id));
}

function hero(p: ThemePage): string {
  const a = p.assessment;
  const stats = p.indicators.filter((i) => i.kind === "value" && i.value !== null && i.value !== undefined).slice(0, 4)
    .map((i) => {
      const d = direction(i.series, i.unit, i.decimals);
      return `<div class="w-stat"><div class="w-stat__n">${esc(valueText(i))}</div><div class="w-stat__l">${esc(i.label)}</div><div class="w-stat__c">${d ? `${icon(d.icon, "s")}${esc(d.text)}` : esc(i.time ? `At ${dateTime(i.time)}` : "")}</div></div>`;
    }).join("");
  const word = a.status === "unknown" && !a.rulesChecked.length ? "not assessed" : LEVEL[a.status].word;
  return `<div class="w-band"><div class="w-band__in page-band">
<div><div class="w-label">${esc(p.title)}, ${esc(p.scope)}</div>
<div class="w-row" style="margin-top:8px;gap:10px 18px"><h1 class="hero-name">${esc(p.title)} status: ${esc(word)}</h1>${derived(a, "l")}</div>
<div style="margin-top:10px">${esc(a.reason)}</div><div class="w-dataage" style="margin-top:4px">Since ${esc(dateTime(a.since))}.${a.previousStatus ? ` Before that: ${esc(LEVEL[a.previousStatus].word)}.` : ""}</div></div>
${stats ? `<div class="w-stats">${stats}</div>` : ""}
<div class="hero-foot"><div>${dataAge(p.sources)}</div></div>
</div></div>`;
}

function strip(p: ThemePage): string {
  const tiles = p.indicators.slice(0, 7).map((i, n) =>
    `<li><a href="#${esc(i.id)}"><span class="w-strip__n">${n + 1}</span><span class="w-strip__name">${esc(i.label)}</span><b>${esc(valueText(i))}</b></a>${i.assessment ? levelTag(i.assessment.status) : ""}</li>`).join("");
  return `<nav aria-label="Indicators"><ol class="w-strip">${tiles}</ol></nav>`;
}

function whyCard(p: ThemePage): string {
  return `<div class="w-card"><h2 class="w-card__title">Why the status is ${esc(LEVEL[p.assessment.status].word)}</h2>
${whyPanel(p.assessment, { alerts: p.alerts, rules: p.rules, label: p.title }).replace("<details ", "<details open ")}
${p.indicators.filter((i) => i.assessment).length > 1 ? `<h3 class="w-s" style="margin:16px 0 0">Each assessed indicator</h3>${p.indicators.filter((i) => i.assessment).map((i) =>
    `<div class="w-issue"><div class="w-issue__body"><div class="w-issue__name">${esc(i.label)}</div><div class="w-issue__sub">${esc(i.assessment!.reason)}</div>${whyPanel(i.assessment!, { alerts: p.alerts, rules: p.rules, label: i.label })}</div>${derived(i.assessment!)}</div>`).join("")}` : ""}
</div>`;
}

function levelKey(): string {
  return `<section class="w-panel"><h2 class="w-panel__title">Levels</h2><div class="w-levelkey">${(["normal", "watch", "stressed", "critical", "unknown"] as const)
    .map((s) => `<div>${levelTag(s)}<span>${esc(LEVEL[s].key)}</span></div>`).join("")}
<div>${tag("Derived", "neutral")}<span>Calculated by this dashboard from a rule. Official alerts keep the issuer's own level.</span></div></div></section>`;
}

function alertLog(p: ThemePage): string {
  const list = [...p.alerts].sort((a, b) => (b.issuedAt > a.issuedAt ? 1 : -1));
  const rows = list.slice(0, 60).map((a) => officialAlertRow(a, p.rules, ISSUER_ICON[a.issuer] ?? p.icon)).join("");
  return `<section><h2 class="w-section__title">Official alerts in force</h2>${rows || `<p class="empty">None in force now.</p>`}${list.length > 60 ? `<p class="w-s">${list.length - 60} more not shown.</p>` : ""}</section>`;
}

function reading(i: IndicatorView): string {
  const s = i.series ?? [];
  if (typeof i.value !== "number") return "";
  const f = (v: number) => withUnit(v, i.unit, i.decimals);
  if (s.length < 2) return `<p class="w-reading"><span class="w-label">Latest value</span>${esc(i.label)} is <b>${esc(f(i.value))}</b> for <b>${esc(dateTime(i.time))}</b>.</p>`;
  const hi = s.reduce((a, b) => (b[1] > a[1] ? b : a));
  const lo = s.reduce((a, b) => (b[1] < a[1] ? b : a));
  const d = direction(s, i.unit, i.decimals);
  return `<p class="w-reading"><span class="w-label">${/T00:00:00/.test(i.time ?? "") ? `Reading for ${esc(dateTime(i.time))}` : `Reading at ${esc(time(i.time))}`}</span>${esc(i.label)} is <b>${esc(f(i.value))}</b>${d ? `, <b>${esc(d.text.toLowerCase())}</b>` : ""}. The highest in this chart is <b>${esc(f(hi[1]))}</b> at <b>${esc(dateTime(hi[0]))}</b>. The lowest is <b>${esc(f(lo[1]))}</b> at <b>${esc(dateTime(lo[0]))}</b>.</p>`;
}

function measure(i: IndicatorView, n: number, total: number, p: ThemePage): string {
  const h = sourceFor(i, p);
  const ser = i.series ?? [];
  const hours = ser.length > 1 ? Math.round((Date.parse(ser.at(-1)![0]) - Date.parse(ser[0][0])) / 3600_000) : 0;
  const about = ABOUT[i.id];
  const aboutHtml = about ? `<div class="w-about"><p>${esc(about.what)}</p><h3>This data tells you</h3><ul class="w-yes">${about.tells.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><h3>It does not tell you</h3><ul class="w-no">${about.notTells.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><h3>How to use it</h3><p>${esc(about.use)}</p></div>`
    : `<div class="w-about"><p>${esc(i.tooltip ?? "")}</p></div>`;
  return `<section class="w-measure" id="${esc(i.id)}"><div class="w-part" style="padding-bottom:10px"><span class="w-label">Measure ${n} of ${total}</span><h2 style="font-size:24px;line-height:30px;margin:4px 0 0">${label(i)}</h2></div>
<div class="w-measure__row"><div class="w-measure__data"><div class="w-card w-figure"><div class="w-row" style="justify-content:space-between"><h3>${esc(i.label)}</h3>${i.stale ? tag("Stale", "neutral") : ""}</div>
${chartTabs(i, hours)}
${reading(i)}
${usual(i)}
${h ? sourceLineFor(h, i.source?.url) : ""}</div></div>${aboutHtml}</div></section>`;
}

function bars(title: string, rows: { name: string; value: number }[], unit: string, note = ""): string {
  if (!rows?.length) return "";
  const max = Math.max(...rows.map((r) => Math.abs(r.value)), 1);
  const total = rows.reduce((a, r) => a + r.value, 0);
  const cells = rows.map((r) => `<div><b>${esc(r.name)}</b></div><div><div class="w-bars__bar${r.value < 0 ? " is-off" : ""}" style="width:${((Math.abs(r.value) / max) * 100).toFixed(1)}%" title="${esc(r.name)}, ${esc(withUnit(r.value, unit, 1))}"></div></div><div class="num">${esc(num(r.value, unit === "MW" ? 0 : 1))}</div><div><span class="w-muted w-s">${r.value < 0 ? "Export" : ""}</span></div>`).join("");
  return `<div class="w-card w-figure"><h3>${esc(title)}</h3><div class="w-bars" role="img" aria-label="${esc(`${title}. ${rows.slice(0, 3).map((r) => `${r.name} ${withUnit(r.value, unit, 1)}`).join(", ")}.`)}"><div class="w-bars__h">Name</div><div class="w-bars__h">Share of ${esc(withUnit(total, unit, unit === "MW" ? 0 : 1))}</div><div class="w-bars__h num">${esc(unit)}</div><div class="w-bars__h"></div>${cells}</div>${note ? `<p class="w-s w-muted">${esc(note)}</p>` : ""}</div>`;
}

function extras(p: ThemePage): string {
  const ex = p.extras;
  const parts: string[] = [];
  const src = (sid: string) => p.sources.find((s) => s.id === sid);
  if (ex.elexon?.breakdown?.generationMix) {
    const b = ex.elexon.breakdown;
    parts.push(`<div>${bars(`Generation by fuel at ${time(b.time)}`, b.generationMix, "MW", "Transmission-connected generation only. Excludes interconnectors.")}${sourceLineFor(src("elexon")!, "https://bmrs.elexon.co.uk/generation-by-fuel-type")}</div>`);
    parts.push(`<div>${bars(`Interconnector flows at ${time(b.time)}`, b.interconnectors, "MW", "Positive is import to GB. Negative is export.")}</div>`);
  }
  if (ex.carbon_intensity?.regional) {
    const rows = [...ex.carbon_intensity.regional].sort((a: any, b: any) => b.value - a.value)
      .map((r: any) => `<tr><th scope="row">${esc(r.region)}</th><td class="num">${esc(num(r.value))}</td><td>${esc(r.index)}</td></tr>`).join("");
    parts.push(`<div class="w-card w-figure"><h3>Carbon intensity forecast by region</h3><div class="w-scroll"><table class="w-table"><thead><tr><th scope="col">Region</th><th scope="col" class="num">gCO2/kWh</th><th scope="col">Index</th></tr></thead><tbody>${rows}</tbody></table></div>${sourceLineFor(src("carbon_intensity")!, "https://carbonintensity.org.uk/")}</div>`);
  }
  if (ex.national_gas?.supplyGroups) {
    parts.push(`<div>${bars("Supply by type now", ex.national_gas.supplyGroups, "mcm/d", "Pipeline terminals carry UK Continental Shelf and Norwegian gas, so they are one group.")}${sourceLineFor(src("national_gas")!, "https://data.nationalgas.com/")}</div>`);
    parts.push(`<div>${bars("Supply by terminal now", ex.national_gas.terminals.filter((t: any) => t.value > 0), "mcm/d")}</div>`);
  }
  if (ex.ea_flood?.byArea && Object.keys(ex.ea_flood.byArea).length) {
    const rows = Object.entries(ex.ea_flood.byArea as Record<string, any>).sort((a, b) => (b[1].severe * 100 + b[1].warning * 10 + b[1].alert) - (a[1].severe * 100 + a[1].warning * 10 + a[1].alert))
      .map(([area, c]) => `<tr><th scope="row">${esc(area)}</th><td class="num">${c.severe}</td><td class="num">${c.warning}</td><td class="num">${c.alert}</td></tr>`).join("");
    parts.push(`<div class="w-card w-figure"><h3>EA warnings by area</h3><div class="w-scroll"><table class="w-table"><thead><tr><th scope="col">EA area</th><th scope="col" class="num">Severe</th><th scope="col" class="num">Warnings</th><th scope="col" class="num">Alerts</th></tr></thead><tbody>${rows}</tbody></table></div>${sourceLineFor(src("ea_flood")!, "https://check-for-flooding.service.gov.uk/")}</div>`);
  }
  if (ex.ukhsa_weather_health?.regions) {
    const regs = ex.ukhsa_weather_health.regions as Record<string, any[]>;
    const names = regs.cold?.map((r) => r.name) ?? [];
    const rows = names.map((n) => `<tr><th scope="row">${esc(n)}</th>${["heat", "cold"].map((k) => { const r = regs[k]?.find((x) => x.name === n); return `<td>${r ? tag(r.status, "neutral") : "—"}</td>`; }).join("")}</tr>`).join("");
    parts.push(`<div class="w-card w-figure"><h3>UKHSA weather-health alerts by region (England)</h3><div class="w-scroll"><table class="w-table"><thead><tr><th scope="col">Region</th><th scope="col">Heat</th><th scope="col">Cold</th></tr></thead><tbody>${rows}</tbody></table></div>${sourceLineFor(src("ukhsa_weather_health")!, "https://ukhsa-dashboard.data.gov.uk/weather-health-alerts")}</div>`);
  }
  if (ex.tfl_rail?.operators) {
    const rows = ex.tfl_rail.operators.map((o: any) => `<tr><th scope="row">${esc(o.name)}</th><td>${o.severity === 10 ? `<span class="w-yn">${icon("check", "s")}Good service</span>` : `<b>${esc(o.status)}</b>`}</td><td>${o.link && /^https:\/\/www\.nationalrail\.co\.uk\//.test(o.link) ? `<a class="w-link" href="${esc(o.link)}">National Rail notice</a>` : esc(o.link ?? "")}</td></tr>`).join("");
    parts.push(`<div class="w-card w-figure"><h3>Train operators</h3><div class="w-scroll"><table class="w-table"><thead><tr><th scope="col">Operator</th><th scope="col">Status</th><th scope="col">Detail</th></tr></thead><tbody>${rows}</tbody></table></div>${sourceLineFor(src("tfl_rail")!, "https://tfl.gov.uk/info-for/open-data-users/")}</div>`);
  }
  if (!parts.length) return "";
  return `<section><h2 class="w-section__title">Breakdown now</h2><div class="cols cols--even" style="margin-top:16px">${parts.join("")}</div></section>`;
}

function indicatorTable(p: ThemePage): string {
  const rows = p.indicators.map((i) => {
    const h = sourceFor(i, p);
    return `<tr id="${i.series?.length ? "" : esc(i.id)}"><th scope="row">${label(i)}</th><td class="num"><b>${esc(valueText(i))}</b></td><td>${esc(i.time ? dateTime(i.time) : i.fetchedAt ? `checked ${dateTime(i.fetchedAt)}` : "—")}</td><td>${h ? esc(h.publisher) : "—"}${i.source?.url ? ` <a class="w-link w-s" href="${esc(i.source.url)}">request</a>` : ""}</td><td>${i.stale ? tag("Stale", "neutral") : tag("Current")}</td><td>${i.assessment ? levelTag(i.assessment.status) : '<span class="w-muted w-s">No rule</span>'}</td></tr>`;
  }).join("");
  return `<section><h2 class="w-section__title">All indicators</h2><div class="w-scroll"><table class="w-table" style="min-width:760px"><thead><tr><th scope="col">Indicator</th><th scope="col" class="num">Value</th><th scope="col">Applies to</th><th scope="col">Source</th><th scope="col">Freshness</th><th scope="col">Status</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
}

function rulesTable(p: ThemePage): string {
  if (!p.rules.length) return `<section><h2 class="w-section__title">Rules</h2><p class="empty">No rules for this theme yet. It shows data only.</p></section>`;
  const rows = [...p.rules].sort((a, b) => ORDER[a.level] - ORDER[b.level]).map((r) => `<tr><td>${levelTag(r.level)}</td><th scope="row">${esc(r.id)} v${r.version}</th><td>${esc(r.plainText)}</td><td class="w-s">${esc(r.rationale)} ${/^https?:/.test(r.rationaleSource) ? `<a class="w-link" href="${esc(r.rationaleSource)}">Source</a>` : `(${esc(r.rationaleSource)})`}</td></tr>`).join("");
  return `<section><h2 class="w-section__title">Rules for this theme</h2><div class="w-scroll"><table class="w-table" style="min-width:760px"><thead><tr><th scope="col">Sets</th><th scope="col">Rule</th><th scope="col">Condition</th><th scope="col">Reason and source</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
}

function sources(p: ThemePage): string {
  return `<section><h2 class="w-section__title">Sources for this page</h2>${p.sources.map((s) => `<div style="margin-top:12px">${sourceLineFor(s)}<p class="w-s w-muted" style="margin:4px 0 0">Licence: ${esc(s.licence)}.${s.lastError ? ` Last error: ${esc(s.lastError)}` : ""}</p></div>`).join("")}</section>`;
}

async function start() {
  try {
    const p = await load<ThemePage>(`themes/${encodeURIComponent(id)}.json`);
    setUpdated(p.generatedAt);
    document.title = `${p.title}: ${LEVEL[p.assessment.status].word} - What’s the situation?`;
    const charted = p.indicators.filter((i) => (i.series?.length ?? 0) > 1 || i.history);
    const hasAlerts = p.indicators.some((i) => i.kind === "alerts");
    main.innerHTML = `${hero(p)}<div class="page">
${strip(p)}
<div class="cols cols--wide-left"><div class="stack">${hasAlerts ? alertLog(p) : ""}${whyCard(p)}</div><div class="stack">${levelKey()}<section class="w-panel"><h2 class="w-panel__title">How this system works</h2>${(CONTEXT[p.id] ?? []).map((t) => `<p class="w-s">${esc(t)}</p>`).join("")}</section></div></div>
${charted.map((i, n) => measure(i, n + 1, charted.length, p)).join("")}
${extras(p)}
${indicatorTable(p)}
${rulesTable(p)}
${sources(p)}
</div>`;
    await fillHistory(main, p.indicators);
  } catch (e) {
    fail(main, e);
  }
}

start();
