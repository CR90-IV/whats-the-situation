// GOV.UK Watch components as HTML strings. Markup copied from the component previews.
import type { Assessment, OfficialAlert, RuleView, SourceHealth, Status } from "./types";
import { ago, dateTime, esc, time, withUnit } from "./format";

export const REPO: string = import.meta.env.VITE_REPO ?? "CR90-IV/whats-the-situation";
export const rawUrl = (ref: string) => `https://github.com/${REPO}/blob/history/${ref}`;

// ------------------------------------------------------------------ icons (Icon component)
const ICONS: Record<string, string> = {
  flood: '<path d="M2 8c2.5-2.2 4.5-2.2 6.7 0s4.2 2.2 6.6 0 4.2-2.2 6.7 0"/><path d="M2 14c2.5-2.2 4.5-2.2 6.7 0s4.2 2.2 6.6 0 4.2-2.2 6.7 0"/><path d="M2 20c2.5-2.2 4.5-2.2 6.7 0s4.2 2.2 6.6 0 4.2-2.2 6.7 0"/>',
  power: '<path d="M13 2 5 14h6l-1 8 9-12h-6z"/>',
  rail: '<rect x="6" y="3" width="12" height="14" rx="3"/><path d="M6 10h12"/><path d="M9.5 13.5h.01"/><path d="M14.5 13.5h.01"/><path d="M9 17l-2 4"/><path d="M15 17l2 4"/>',
  fuel: '<path d="M12 3c3 4 6 7.2 6 11a6 6 0 0 1-12 0c0-3.800 3-7 6-11z"/>',
  health: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M12 8v8"/><path d="M8 12h8"/>',
  rain: '<path d="M7 14a4 4 0 0 1 .6-7.960A5.500 5.500 0 0 1 18 7.500 3.300 3.300 0 0 1 17.500 14z"/><path d="M8.500 17l-1 3.500"/><path d="M12.500 17l-1 3.500"/><path d="M16.500 17l-1 3.500"/>',
  cold: '<path d="M12 3v18"/><path d="M4.200 7.500l15.600 9"/><path d="M19.800 7.500l-15.600 9"/>',
  up: '<path d="M6 18 18 6"/><path d="M9 6h9v9"/>',
  down: '<path d="M6 6l12 12"/><path d="M18 9v9H9"/>',
  level: '<path d="M4 12h16"/><path d="M14 6l6 6-6 6"/>',
  check: '<path d="M5 12.500l4.500 4.500L19 7.500"/>',
  wind: '<path d="M3 9h11a3 3 0 1 0-3-3"/><path d="M3 14h15a3 3 0 1 1-3 3"/>',
  temp: '<path d="M10 14V5a2 2 0 0 1 4 0v9a4 4 0 1 1-4 0z"/>',
  road: '<path d="M7 3 4 21"/><path d="M17 3l3 18"/><path d="M12 5v2"/><path d="M12 11v2"/><path d="M12 17v2"/>',
  air: '<path d="M12 3v17"/><path d="M12 9l9 5"/><path d="M12 9l-9 5"/><path d="M12 18l3.500 2.500"/><path d="M12 18l-3.500 2.500"/>',
  ship: '<path d="M3 15h18l-2.500 5h-13z"/><path d="M7 15v-5h10v5"/><path d="M12 10V5"/>',
  next: '<path d="M4 12h15"/><path d="M13 6l6 6-6 6"/>',
  alert: '<path d="M12 3 2.500 20h19z"/><path d="M12 10v4.500"/><path d="M12 17.300h.01"/>',
};

export function icon(name: string, size: "" | "s" | "l" = ""): string {
  const cls = size ? `w-icon w-icon--${size}` : "w-icon";
  return `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] ?? ICONS.level}</svg>`;
}
export const iconPaths = (name: string) => ICONS[name] ?? ICONS.level;

// ------------------------------------------------------------------ levels (SeverityTag)
// The plan's four statuses use the Watch level styles: Normal = stable, Watch = elevated,
// Stressed = serious, Critical = critical. The word is always shown with the meter.
export const LEVEL: Record<Status, { cls: string; segs: number; word: string; key: string }> = {
  normal: { cls: "w-tag--stable", segs: 1, word: "Normal", key: "No rule fired. No action." },
  watch: { cls: "w-tag--elevated", segs: 2, word: "Watch", key: "Outside normal, or a first-step notice is in force. Watch it." },
  stressed: { cls: "w-tag--serious", segs: 3, word: "Stressed", key: "A strong warning is in force or a value is far outside normal." },
  critical: { cls: "w-tag--critical", segs: 4, word: "Critical", key: "An emergency step is in force, or an extreme value." },
  unknown: { cls: "w-tag--neutral", segs: 0, word: "Unknown", key: "No rule could be checked, or no rules exist yet." },
};
export const ORDER: Record<Status, number> = { unknown: -1, normal: 0, watch: 1, stressed: 2, critical: 3 };

function meter(segs: number): string {
  if (!segs) return "";
  return `<span class="w-meter" aria-hidden="true">${[1, 2, 3, 4].map((i) => (i <= segs ? '<i class="on"></i>' : "<i></i>")).join("")}</span>`;
}

export function levelTag(status: Status, opts: { size?: "l"; text?: string } = {}): string {
  const l = LEVEL[status] ?? LEVEL.unknown;
  const size = opts.size ? ` w-tag--${opts.size}` : "";
  return `<span class="w-tag ${l.cls}${size}">${meter(l.segs)}${esc(opts.text ?? l.word)}</span>`;
}

export const tag = (text: string, kind: "" | "neutral" | "due" = "") =>
  `<span class="w-tag${kind ? ` w-tag--${kind}` : ""}">${esc(text)}</span>`;

/** Derived status: our level plus the "Derived" tag. Never used for an official alert. */
export function derived(a: Assessment, size?: "l"): string {
  const text = a.status === "unknown" && a.ruleId === "none" && !a.rulesChecked.length ? "Not assessed" : undefined;
  return `<span class="w-row" style="gap:6px">${levelTag(a.status, { size, text })}${tag("Derived", "neutral")}${a.stale ? tag("Stale", "neutral") : ""}</span>`;
}

// ------------------------------------------------------------------ SourceLine / DataAge
export type SourceType = "official" | "calculated" | "thirdparty";
export function sourceLine(type: SourceType, text: string, cadence: string, last?: string | null, caution?: string): string {
  const t = type === "official" ? tag("Official") : tag(type === "calculated" ? "Calculated here" : "Third party", "neutral");
  return `<div class="w-source"><span class="w-label">Where this data comes from</span><div class="w-row" style="gap:6px 12px">${t}<span>${text}</span><span class="w-muted">${esc(cadence)}. Last update ${esc(dateTime(last))}.${caution ? ` <b style="color:var(--ink)">${esc(caution)}</b>` : ""}</span></div></div>`;
}

export function cadenceText(min: number): string {
  if (min < 60) return `Checked every ${min} minutes`;
  if (min === 60) return "Checked every hour";
  if (min < 1440) return `Checked every ${min / 60} hours`;
  return "Checked daily";
}

export function sourceLineFor(h: SourceHealth, url?: string): string {
  const link = url ? `<a class="w-link" href="${esc(url)}">${esc(h.publisher)}</a>` : esc(h.publisher);
  const caution = h.official ? (h.state !== "fresh" ? "This source is late. Last good data is shown." : undefined)
    : "Third-party relay. Check the operator for detail.";
  return sourceLine(h.official ? "official" : "thirdparty", `${link}. ${esc(h.attribution)}`, cadenceText(h.cadenceMinutes), h.lastSuccess, caution);
}

export function dataAge(health: SourceHealth[]): string {
  const late = health.filter((h) => h.state !== "fresh");
  const fresh = health.filter((h) => h.state === "fresh");
  const oldest = fresh.map((h) => h.lastSuccess!).sort()[0];
  const official = health.filter((h) => h.official).length;
  const lines: string[] = [];
  if (!late.length) {
    lines.push(`<div class="w-dataage">${icon("check", "s")}All ${health.length} data sources are current. Oldest data: ${esc(time(oldest))}. ${official} official, ${health.length - official} third party.</div>`);
  } else {
    for (const h of late) {
      const what = h.state === "failed" ? "failed at the last check" : h.state === "never" ? "has not run yet" : "is late";
      lines.push(`<div class="w-dataage w-dataage--late">${icon("alert", "s")}${esc(h.publisher)} data ${what}. Last good data: ${esc(dateTime(h.lastSuccess))}.</div>`);
    }
    if (fresh.length) lines.push(`<div class="w-dataage">${icon("check", "s")}${fresh.length} other sources are current.</div>`);
  }
  return lines.join("");
}

export function stateWords(h: SourceHealth): string {
  switch (h.state) {
    case "fresh": return `<span class="w-yn">${icon("check", "s")}Current</span>`;
    case "stale": return `<span class="w-dataage w-dataage--late">${icon("alert", "s")}Late</span>`;
    case "failed": return `<span class="w-dataage w-dataage--late">${icon("alert", "s")}Failed</span>`;
    default: return `<span class="w-dataage w-dataage--late">${icon("alert", "s")}Not run yet</span>`;
  }
}

// ------------------------------------------------------------------ the "Why?" panel
export function rulesForAlert(a: OfficialAlert, rules: RuleView[]): RuleView[] {
  return rules.filter((r) => r.condition.type === "alert_active" && r.condition.issuer === a.issuer
    && (!r.condition.types || r.condition.types.includes(a.type))
    && (!r.condition.levels || r.condition.levels.includes(a.level)));
}

function inputsTable(a: Assessment): string {
  if (!a.inputs.length) return "<p>No inputs.</p>";
  const rows = a.inputs.map((i) => {
    const src = /^https?:/.test(i.source) ? `<a class="w-link" href="${esc(i.source)}">source</a>` : esc(i.source);
    return `<tr><th scope="row">${esc(i.name)}</th><td class="num"><b>${esc(withUnit(i.value, i.unit === "issuer level" ? "" : i.unit))}</b></td><td>${esc(dateTime(i.observedAt))}</td><td>${i.fetchedAt ? esc(dateTime(i.fetchedAt)) : "—"}</td><td>${src}</td></tr>`;
  }).join("");
  return `<div class="w-scroll"><table class="w-table" style="min-width:560px"><thead><tr><th scope="col">Input</th><th scope="col" class="num">Value</th><th scope="col">Observed</th><th scope="col">Fetched</th><th scope="col">Source</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

export function whyPanel(a: Assessment, ctx: { alerts: OfficialAlert[]; rules: RuleView[]; label: string }): string {
  const trig = ctx.alerts.filter((x) => a.triggeredByAlerts.includes(x.id));
  const origin = trig.length
    ? `Derived by this dashboard from ${trig.length} official alert${trig.length > 1 ? "s" : ""}:<ul class="w-list">${trig.map((x) =>
        `<li>${tag(x.issuer, "neutral")} ${tag(x.level, "neutral")} ${esc(x.issuerText)} <a class="w-link" href="${esc(x.sourceUrl)}">Issuer page</a>${x.rawRef ? ` · <a class="w-link" href="${esc(rawUrl(x.rawRef))}">Raw payload</a>` : ""}</li>`).join("")}</ul>`
    : "Derived by this dashboard from the inputs below.";
  const ruleIds = a.rulesChecked.map((r) => r.replace(/\.v\d+$/, ""));
  const checked = ctx.rules.filter((r) => ruleIds.includes(r.id));
  const ruleList = checked.map((r) => {
    const fired = a.ruleId === `${r.id}.v${r.version}`;
    return `<li>${levelTag(r.level)} <b>${esc(r.id)} v${r.version}</b>${fired ? " (fired)" : ""}: ${esc(r.plainText)} <span class="w-muted">Reason: ${esc(r.rationale)} ${/^https?:/.test(r.rationaleSource) ? `<a class="w-link" href="${esc(r.rationaleSource)}">Source</a>` : `(${esc(r.rationaleSource)})`}</span></li>`;
  }).join("");
  const comparison = [
    a.threshold ? `Threshold: <b>${esc(a.threshold)}</b>.` : "",
    a.baseline ? `Baseline: p10 ${a.baseline.p10}, p50 ${a.baseline.p50}, p90 ${a.baseline.p90}. Method: ${esc(a.baseline.method)}. Years: ${esc(a.baseline.years)}.` : "No baseline is used for this status yet. Baselines need history (Phase 2).",
  ].join(" ");
  const timing = `${LEVEL[a.status].word} since ${esc(dateTime(a.since))}.${a.previousStatus ? ` Previous status: ${LEVEL[a.previousStatus]?.word ?? a.previousStatus}.` : ""}`;
  const notes = a.confidenceNotes.length ? `<ul class="w-list">${a.confidenceNotes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>` : "None.";
  return `<details class="w-details why"><summary>Why? <span class="w-vh">${esc(ctx.label)} is ${LEVEL[a.status].word}</span></summary><div class="w-details__body">
<p style="margin:0 0 10px"><b>${esc(a.reason)}</b></p>
<dl class="w-summary why__list">
<div><dt>1. Origin</dt><dd>${origin}</dd></div>
<div><dt>2. Rule</dt><dd>${a.ruleId === "none" ? "No rule fired." : `<b>${esc(a.ruleId)}</b>: ${esc(a.ruleText)}`}${ruleList ? `<ul class="w-list">${ruleList}</ul>` : ""}<a class="w-link" href="https://github.com/${REPO}/blob/main/config/rules.yaml">See config/rules.yaml</a></dd></div>
<div><dt>3. Inputs</dt><dd>${inputsTable(a)}</dd></div>
<div><dt>4. Comparison</dt><dd>${comparison}</dd></div>
<div><dt>5. Timing</dt><dd>${timing}</dd></div>
<div><dt>6. Confidence notes</dt><dd>${notes}</dd></div>
</dl></div></details>`;
}

// ------------------------------------------------------------------ official alert row
export function officialAlertRow(a: OfficialAlert, rules: RuleView[], iconName: string): string {
  const sets = rulesForAlert(a, rules).sort((x, y) => ORDER[y.level] - ORDER[x.level])[0];
  const when = [
    `Issued ${dateTime(a.issuedAt)}`,
    a.validFrom ? `from ${dateTime(a.validFrom)}` : "",
    a.validTo ? `to ${dateTime(a.validTo)}` : "",
  ].filter(Boolean).join(" ");
  const areas = a.areas.length ? `<span class="w-s w-muted">${esc(a.areas.slice(0, 3).join(", "))}${a.areas.length > 3 ? ` and ${a.areas.length - 3} more` : ""}</span>` : "";
  return `<div class="w-issue">${icon(iconName)}<div class="w-issue__body">
<div class="w-row" style="gap:6px 10px">${tag(a.issuer, "neutral")}${tag(a.level, "neutral")}<span class="w-issue__name">${esc(a.type)}</span> ${areas}</div>
<div class="w-issue__sub">${esc(a.issuerText)}</div>
<div class="w-issue__sub w-muted">${esc(when)}. <a class="w-link" href="${esc(a.sourceUrl)}">Issuer page</a>${a.rawRef ? ` · <a class="w-link" href="${esc(rawUrl(a.rawRef))}">Raw payload</a>` : ""} · Fetched ${esc(ago(a.fetchedAt))}</div>
</div>${sets ? `<span class="w-row" style="gap:6px" title="Rule ${esc(sets.id)} v${sets.version}: ${esc(sets.plainText)}"><span class="w-s w-muted">Rule sets</span>${levelTag(sets.level)}</span>` : `<span class="w-s w-muted">No rule uses this level</span>`}</div>`;
}

export const ISSUER_ICON: Record<string, string> = {
  NESO: "power", "National Gas": "fuel", "Environment Agency": "flood", "Met Office": "wind", UKHSA: "health",
};
