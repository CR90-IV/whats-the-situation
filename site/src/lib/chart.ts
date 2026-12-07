// TrendChart: one measure, one axis, brand line, "now" marker. Marks are SVG; labels are text.
import { esc, num, time, withUnit } from "./format";

type Pt = [string, number];

function niceTicks(lo: number, hi: number, n = 3): number[] {
  if (lo === hi) { lo -= 1; hi += 1; }
  const step0 = (hi - lo) / n;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0) ?? step0;
  const out: number[] = [];
  for (let v = Math.floor(lo / step) * step; v <= hi + step / 2; v += step) out.push(+v.toFixed(10));
  return out;
}

export function trendChart(series: Pt[], opts: { unit: string; decimals: number; label: string; hours: number }): string {
  const pts = series.filter((p) => Number.isFinite(p[1]));
  if (pts.length < 2) return `<p class="w-muted">Not enough data for a chart yet. The chart fills as runs collect data.</p>`;
  const W = 600, H = 190, plotW = 552, top = 14, bottom = 160;
  const t0 = new Date(pts[0][0]).getTime();
  const t1 = new Date(pts[pts.length - 1][0]).getTime();
  const vals = pts.map((p) => p[1]);
  const ticks = niceTicks(Math.min(...vals), Math.max(...vals));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const x = (t: string) => ((new Date(t).getTime() - t0) / Math.max(1, t1 - t0)) * plotW;
  const y = (v: number) => bottom - ((v - lo) / (hi - lo || 1)) * (bottom - top);
  const d = pts.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)} ${y(p[1]).toFixed(1)}`).join(" ");
  const area = `${d} L${x(pts[pts.length - 1][0]).toFixed(1)} ${bottom} L0 ${bottom} Z`;
  const last = pts[pts.length - 1];
  const min = pts.reduce((a, b) => (b[1] < a[1] ? b : a));
  const max = pts.reduce((a, b) => (b[1] > a[1] ? b : a));
  const f = (v: number) => withUnit(v, opts.unit, opts.decimals);
  const aria = `${opts.label} over the last ${opts.hours <= 72 ? `${opts.hours} hours` : `${Math.round(opts.hours / 24)} days`}. It was ${f(pts[0][1])} at ${time(pts[0][0])} and is ${f(last[1])} at ${time(last[0])}. Highest ${f(max[1])} at ${time(max[0])}. Lowest ${f(min[1])} at ${time(min[0])}.`;
  const grid = ticks.map((v) => `<line x1="0" y1="${y(v).toFixed(1)}" x2="${plotW}" y2="${y(v).toFixed(1)}" stroke="${v === lo ? "#b1b4b6" : "#e8f1f8"}" stroke-width="1"></line><text x="${plotW + 6}" y="${(y(v) + 4).toFixed(1)}" font-size="12" fill="#505a5f">${esc(num(v, opts.decimals > 2 ? 2 : opts.decimals))}</text>`).join("");
  const xl = [pts[0][0], pts[Math.floor(pts.length / 2)][0]].map((t, i) =>
    `<text x="${i ? x(t) - 20 : 0}" y="180" font-size="12" fill="#505a5f">${esc(time(t))}</text>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(aria)}" style="display:block;width:100%;height:auto;font-family:'Atkinson Hyperlegible Next',Arial,sans-serif">
${grid}<path d="${area}" fill="#e8f1f8"></path><path d="${d}" fill="none" stroke="#1d70b8" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"></path>
<circle cx="${x(last[0]).toFixed(1)}" cy="${y(last[1]).toFixed(1)}" r="7" fill="#00ffe0" stroke="#0b0c0c" stroke-width="2"></circle>
${xl}<text x="${Math.max(0, x(last[0]) - 64)}" y="180" font-size="12" font-weight="700" fill="#0b0c0c">Now ${esc(time(last[0]))}</text></svg>`;
}

/** Small quiet line for issue rows. Decorative: the value is always shown as text next to it. */
export function sparkline(series?: Pt[]): string {
  const pts = (series ?? []).filter((p) => Number.isFinite(p[1]));
  if (pts.length < 2) return "";
  const W = 96, H = 24;
  const vals = pts.map((p) => p[1]);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const t0 = new Date(pts[0][0]).getTime(), t1 = new Date(pts[pts.length - 1][0]).getTime();
  const d = pts.map((p, i) => {
    const xx = ((new Date(p[0]).getTime() - t0) / Math.max(1, t1 - t0)) * W;
    const yy = H - 2 - ((p[1] - lo) / (hi - lo || 1)) * (H - 4);
    return `${i ? "L" : "M"}${xx.toFixed(1)} ${yy.toFixed(1)}`;
  }).join(" ");
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true"><path d="${d}" fill="none" stroke="#1d70b8" stroke-width="2" stroke-linejoin="round"></path></svg>`;
}

/** Direction in words and an arrow, from a series: compares now with the value about `hours` ago. */
export function direction(series: Pt[] | undefined, unit: string, decimals: number, hours = 24): { icon: string; text: string } | null {
  if (!series || series.length < 2) return null;
  const last = series[series.length - 1];
  const target = new Date(last[0]).getTime() - hours * 3600_000;
  const ref = series.find((p) => new Date(p[0]).getTime() >= target) ?? series[0];
  if (ref === last) return null;
  const diff = last[1] - ref[1];
  const since = time(ref[0]);
  const ageH = Math.round((new Date(last[0]).getTime() - new Date(ref[0]).getTime()) / 3600_000);
  const when = ageH >= 20 ? `since ${since} yesterday` : `since ${since}`;
  if (Math.abs(diff) < 10 ** -decimals / 2) return { icon: "level", text: `No change ${when}` };
  return { icon: diff > 0 ? "up" : "down", text: `${diff > 0 ? "Up" : "Down"} ${withUnit(Math.abs(diff), unit, decimals)} ${when}` };
}

// ------------------------------------------------------------------ history charts (Phase 2)
// AnnotatedPlot style: brand line, wash normal band, chart-quiet for past years. Labels are HTML-safe SVG text.

export interface XY { x: number; y: number }
export interface Band { x: number; lo: number; hi: number }

interface PlotOpts {
  unit: string;
  decimals: number;
  aria: string;
  xLabels: { x: number; text: string }[];
  x0: number;
  x1: number;
  now?: XY;
}

export function plot(main: XY[], band: Band[], quiet: XY[][], o: PlotOpts): string {
  const W = 600, H = 200, plotW = 548, top = 12, bottom = 168;
  const all = [...main.map((p) => p.y), ...band.flatMap((b) => [b.lo, b.hi]), ...quiet.flat().map((p) => p.y)].filter(Number.isFinite);
  if (!all.length) return "";
  const ticks = niceTicks(Math.min(...all), Math.max(...all));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const x = (v: number) => ((v - o.x0) / Math.max(1e-9, o.x1 - o.x0)) * plotW;
  const y = (v: number) => bottom - ((v - lo) / (hi - lo || 1)) * (bottom - top);
  const line = (pts: XY[]) => pts.map((p, i) => `${i ? "L" : "M"}${x(p.x).toFixed(1)} ${y(p.y).toFixed(1)}`).join(" ");
  const bandPath = band.length > 1
    ? `M${band.map((b) => `${x(b.x).toFixed(1)} ${y(b.hi).toFixed(1)}`).join(" L")} L${[...band].reverse().map((b) => `${x(b.x).toFixed(1)} ${y(b.lo).toFixed(1)}`).join(" L")} Z`
    : "";
  const grid = ticks.map((v) => `<line x1="0" y1="${y(v).toFixed(1)}" x2="${plotW}" y2="${y(v).toFixed(1)}" stroke="${v === lo ? "#b1b4b6" : "#e8f1f8"}" stroke-width="1"></line><text x="${plotW + 6}" y="${(y(v) + 4).toFixed(1)}" font-size="12" fill="#505a5f">${esc(num(v, o.decimals > 2 ? 2 : o.decimals))}</text>`).join("");
  const xl = o.xLabels.map((l) => `<text x="${Math.min(plotW - 30, Math.max(0, x(l.x) - 12)).toFixed(1)}" y="188" font-size="12" fill="#505a5f">${esc(l.text)}</text>`).join("");
  const nowMark = o.now ? `<circle cx="${x(o.now.x).toFixed(1)}" cy="${y(o.now.y).toFixed(1)}" r="7" fill="#00ffe0" stroke="#0b0c0c" stroke-width="2"></circle>` : "";
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.aria)}" style="display:block;width:100%;height:auto;font-family:'Atkinson Hyperlegible Next',Arial,sans-serif">
${grid}${bandPath ? `<path d="${bandPath}" fill="#d2e2f1"></path>` : ""}
${quiet.filter((q) => q.length > 1).map((q) => `<path d="${line(q)}" fill="none" stroke="#bbd4ea" stroke-width="2" stroke-linejoin="round"></path>`).join("")}
${main.length > 1 ? `<path d="${line(main)}" fill="none" stroke="#1d70b8" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"></path>` : ""}
${nowMark}${xl}</svg>`;
}

/** RangeBar: where the value is against the usual range (p10 to p90) for this week. */
export function rangeBar(value: number, b: { p10: number; p50: number; p90: number }, unit: string, decimals: number, aria: string): string {
  const lo0 = Math.min(value, b.p10), hi0 = Math.max(value, b.p90);
  const pad = (hi0 - lo0) * 0.15 || Math.abs(value) * 0.1 || 1;
  const lo = lo0 - pad, hi = hi0 + pad;
  const pos = (v: number) => (((v - lo) / (hi - lo)) * 100).toFixed(1);
  const f = (v: number) => num(v, decimals > 2 ? 2 : decimals);
  return `<div class="w-range" role="img" aria-label="${esc(aria)}">
<span class="w-range__label" style="left:${pos(value)}%">Now ${esc(withUnit(value, unit, decimals))}</span>
<div class="w-range__track"><span class="w-range__band" style="left:${pos(b.p10)}%;width:${(+pos(b.p90) - +pos(b.p10)).toFixed(1)}%"></span><span class="w-range__now" style="left:${pos(value)}%"></span></div>
<span class="w-range__tick" style="left:${pos(b.p10)}%;transform:translateX(-50%)">${esc(f(b.p10))}</span><span class="w-range__tick" style="left:${pos(b.p50)}%;transform:translateX(-50%)">${esc(f(b.p50))}</span><span class="w-range__tick" style="left:${pos(b.p90)}%;transform:translateX(-50%)">${esc(f(b.p90))}</span></div>`;
}
