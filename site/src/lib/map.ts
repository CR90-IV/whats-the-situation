// SituationMap: real ONS region boundaries (GB only). An area issue is a region fill in the level colour.
import regions from "../assets/gb-regions.json";
import { esc } from "./format";
import type { Status } from "./types";

const FILL: Record<Status, string> = {
  critical: "#942514", stressed: "#f4cdc6", watch: "#fff7bf", normal: "#d3e2f0", unknown: "#d3e2f0",
};
const LABELS: [string, number, number][] = [["Scotland", 205, 340], ["Wales", 222, 722], ["England", 322, 700]];

export function situationMap(levels: Record<string, Status>, finding: string, notes: Record<string, string>): string {
  const paths = Object.entries(regions.regions as Record<string, string>).map(([name, d]) => {
    const st = levels[name] ?? "normal";
    const title = notes[name] ? `${name}: ${notes[name]}` : `${name}: nothing in force`;
    return `<path d="${d}" fill="${FILL[st]}" stroke="#ffffff" stroke-width="1" stroke-linejoin="round"><title>${esc(title)}</title></path>`;
  }).join("");
  const labels = LABELS.map(([t, x, y]) => `<text x="${x}" y="${y}" font-size="12" font-weight="700" fill="#3d5f85" text-anchor="middle" letter-spacing="0.5">${t}</text>`).join("");
  return `<svg viewBox="90 0 450 910" role="img" aria-label="${esc(finding)}" style="display:block;width:100%;max-width:420px;height:auto;margin:0 auto;font-family:'Atkinson Hyperlegible Next',Arial,sans-serif">${paths}${labels}</svg>`;
}
