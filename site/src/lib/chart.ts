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
  const aria = `${opts.label} over the last ${opts.hours} hours. It was ${f(pts[0][1])} at ${time(pts[0][0])} and is ${f(last[1])} at ${time(last[0])}. Highest ${f(max[1])} at ${time(max[0])}. Lowest ${f(min[1])} at ${time(min[0])}.`;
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
