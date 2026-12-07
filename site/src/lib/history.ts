// History and baselines on a MeasureSection: "Is this normal?", the 30-day chart and the season chart.
import { plot, rangeBar, trendChart, type Band, type XY } from "./chart";
import { esc, longDate, withUnit } from "./format";
import { load } from "./layout";
import type { BaselineWeek, IndicatorView, SeriesFile } from "./types";

const DAY = 86_400_000;

export function isoWeek(d: Date): number {
  const t = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()));
  const day = t.getUTCDay() || 7;
  t.setUTCDate(t.getUTCDate() + 4 - day);
  const y0 = new Date(Date.UTC(t.getUTCFullYear(), 0, 1));
  return Math.ceil(((t.getTime() - y0.getTime()) / DAY + 1) / 7);
}

/** One sentence and a RangeBar: where the latest value sits against the usual range for this week. */
export function usual(i: IndicatorView): string {
  const b = i.baseline;
  if (!b || typeof i.value !== "number") {
    return i.history ? "" : `<p class="w-s w-muted">No usual range yet. This needs history for this week of the year from earlier years.</p>`;
  }
  const f = (v: number) => withUnit(v, i.unit, i.decimals);
  const where = i.value > b.p90 ? "above the usual range" : i.value < b.p10 ? "below the usual range" : "inside the usual range";
  const week = b.week ? `week ${b.week}` : "this week of the year";
  const prov = b.provisional ? ` This range is provisional: it uses fewer than 3 years.` : "";
  const text = `Usual range for ${week}: ${f(b.p10)} to ${f(b.p90)} (the middle 80% of values in ${b.years}). The median is ${f(b.p50)}. Now ${f(i.value)}: ${where}.${prov}`;
  return `<div class="w-usual"><h4 class="w-label" style="margin:12px 0 0">Is this normal?</h4>
${rangeBar(i.value, b, i.unit, i.decimals, text)}
<p class="w-reading" style="margin-top:4px">${esc(text)}</p></div>`;
}

function weekBand(weeks: BaselineWeek[]): Map<number, BaselineWeek> {
  return new Map(weeks.map((w) => [w.w, w]));
}

function tabs(id: string, items: { key: string; label: string; body: string }[], selected = 0): string {
  const btn = items.map((t, n) => `<button class="w-tabs__tab" role="tab" aria-selected="${n === selected}" aria-controls="${id}-${t.key}" id="${id}-${t.key}-tab"${n === selected ? "" : ' tabindex="-1"'}>${esc(t.label)}</button>`).join("");
  const panels = items.map((t, n) => `<div class="w-tabs__panel" role="tabpanel" id="${id}-${t.key}" aria-labelledby="${id}-${t.key}-tab"${n === selected ? "" : " hidden"}>${t.body}</div>`).join("");
  return `<div class="w-tabs" data-tabs><div class="w-tabs__list" role="tablist" aria-label="Time range">${btn}</div>${panels}</div>`;
}

/** "Last 48 hours" up to 3 days, then "Last 81 days". */
export function spanText(hours: number): string {
  return hours <= 72 ? `Last ${hours} hours` : `Last ${Math.round(hours / 24)} days`;
}

/** Chart area of a MeasureSection. The history panels fill in after load (fillHistory). */
export function chartTabs(i: IndicatorView, hours: number): string {
  const id = `m-${i.id.replace(/[^a-z0-9]/gi, "-")}`;
  const items: { key: string; label: string; body: string }[] = [];
  if ((i.series?.length ?? 0) > 1) {
    items.push({ key: "live", label: spanText(hours), body: trendChart(i.series!, { unit: i.unit, decimals: i.decimals, label: i.label, hours }) });
  }
  if (i.history) {
    items.push({ key: "days", label: "Recent days", body: `<div data-hist="${esc(i.id)}" data-view="days"><p class="w-muted">Loading history.</p></div>` });
    items.push({ key: "season", label: "This year and past years", body: `<div data-hist="${esc(i.id)}" data-view="season"><p class="w-muted">Loading history.</p></div>` });
  }
  if (items.length === 1) return items[0].body;
  return tabs(id, items);
}

function daysView(s: SeriesFile, i: IndicatorView): string {
  const band = weekBand(s.baseline.weeks);
  const last = s.daily.length ? Date.parse(s.daily[s.daily.length - 1][0]) : Date.now();
  const recent30 = s.daily.filter((d) => Date.parse(d[0]) > last - 30 * DAY);
  const sparse = recent30.length < 12; // weekly or monthly data: show a year
  const span = sparse ? 365 : 30;
  const rows = s.daily.filter((d) => Date.parse(d[0]) > last - span * DAY);
  if (rows.length < 2) return `<p class="w-muted">Not enough history yet for this chart.</p>`;
  const main: XY[] = rows.map((d) => ({ x: Date.parse(d[0]), y: d[1] }));
  const b: Band[] = rows.flatMap((d) => {
    const w = band.get(isoWeek(new Date(d[0])));
    return w ? [{ x: Date.parse(d[0]), lo: w.p10, hi: w.p90 }] : [];
  });
  const x0 = main[0].x, x1 = main[main.length - 1].x;
  const lab = (t: number) => new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
  const f = (v: number) => withUnit(v, s.unit, i.decimals);
  const lastRow = rows[rows.length - 1];
  const lw = band.get(isoWeek(new Date(lastRow[0])));
  const aria = `${i.label}, ${sparse ? "each value" : "daily average"} over the last ${sparse ? "12 months" : "30 days"}. Latest ${longDate(lastRow[0])}: ${f(lastRow[1])}.${lw ? ` The usual range for that week is ${f(lw.p10)} to ${f(lw.p90)}.` : ""}`;
  const svg = plot(main, b, [], { unit: s.unit, decimals: i.decimals, aria, x0, x1, xLabels: [x0, (x0 + x1) / 2, x1].map((t) => ({ x: t, text: lab(t) })), now: main[main.length - 1] });
  return `${svg}<p class="w-s w-muted">Line: ${sparse ? "each published value" : "daily average"}. Shaded: usual range for each week (middle 80% of values in ${esc(s.baseline.years)}).${b.length ? "" : " No usual range yet."}</p>`;
}

function seasonView(s: SeriesFile, i: IndicatorView): string {
  const years = Object.keys(s.seasons).sort();
  if (!years.length) return `<p class="w-muted">Not enough history yet for this chart.</p>`;
  const cur = years[years.length - 1];
  const past = years.slice(0, -1).filter((y) => s.seasons[y].length > 4);
  const main: XY[] = s.seasons[cur].map(([w, v]) => ({ x: w, y: v }));
  const quiet: XY[][] = past.map((y) => s.seasons[y].map(([w, v]) => ({ x: w, y: v })));
  const b: Band[] = s.baseline.weeks.map((w) => ({ x: w.w, lo: w.p10, hi: w.p90 }));
  const f = (v: number) => withUnit(v, s.unit, i.decimals);
  const lastPt = main[main.length - 1];
  const lw = lastPt ? s.baseline.weeks.find((w) => w.w === lastPt.x) : undefined;
  const aria = `Weekly average of ${i.label} in ${cur}, against ${past.length ? `${past[0]} to ${past[past.length - 1]}` : "no earlier years"}.${lastPt ? ` Week ${lastPt.x}: ${f(lastPt.y)}.` : ""}${lw ? ` Usual range for that week: ${f(lw.p10)} to ${f(lw.p90)}.` : ""}`;
  const months: [number, string][] = [[1, "Jan"], [14, "Apr"], [27, "Jul"], [40, "Oct"], [52, "Dec"]];
  const svg = plot(main, b, quiet, { unit: s.unit, decimals: i.decimals, aria, x0: 1, x1: 53, xLabels: months.map(([x, text]) => ({ x, text })), now: lastPt });
  return `${svg}<p class="w-s w-muted">Dark line: ${esc(cur)}, weekly average. Pale lines: ${past.length ? `${esc(past[0])} to ${esc(past[past.length - 1])}` : "none yet"}. Shaded: usual range (middle 80% of values in ${esc(s.baseline.years)}). ${esc(s.baseline.method)}</p>
<p class="w-s w-muted">History from ${esc(longDate(s.first))}.</p>`;
}

/** Load series/<id>.json for each history panel on the page, and turn on the tabs. */
export async function fillHistory(root: HTMLElement, indicators: IndicatorView[]): Promise<void> {
  wireTabs(root);
  const byId = new Map(indicators.map((i) => [i.id, i]));
  const ids = [...new Set([...root.querySelectorAll<HTMLElement>("[data-hist]")].map((e) => e.dataset.hist!))];
  await Promise.all(ids.map(async (id) => {
    const els = root.querySelectorAll<HTMLElement>(`[data-hist="${CSS.escape(id)}"]`);
    try {
      const s = await load<SeriesFile>(`series/${encodeURIComponent(id)}.json`);
      const i = byId.get(id)!;
      els.forEach((el) => { el.innerHTML = el.dataset.view === "season" ? seasonView(s, i) : daysView(s, i); });
    } catch {
      els.forEach((el) => { el.innerHTML = `<p class="w-muted">History is not available now.</p>`; });
    }
  }));
}

function wireTabs(root: HTMLElement): void {
  root.querySelectorAll<HTMLElement>("[data-tabs]").forEach((t) => {
    const tabs = [...t.querySelectorAll<HTMLButtonElement>('[role="tab"]')];
    const select = (n: number) => tabs.forEach((b, k) => {
      b.setAttribute("aria-selected", String(k === n));
      b.tabIndex = k === n ? 0 : -1;
      t.querySelector<HTMLElement>(`#${CSS.escape(b.getAttribute("aria-controls")!)}`)!.hidden = k !== n;
      if (k === n) b.focus();
    });
    tabs.forEach((b, n) => {
      b.addEventListener("click", () => select(n));
      b.addEventListener("keydown", (e) => {
        if (e.key === "ArrowRight") select((n + 1) % tabs.length);
        if (e.key === "ArrowLeft") select((n - 1 + tabs.length) % tabs.length);
      });
    });
  });
}
