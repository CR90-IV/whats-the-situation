import "../styles/tokens.css";
import "../styles/bundle.css";
import "../styles/app.css";
import { dateTime, esc } from "../lib/format";
import { fail, load, setUpdated, shell } from "../lib/layout";
import type { EventView } from "../lib/types";
import { icon, ISSUER_ICON, rawUrl, tag } from "../lib/ui";

const main = shell({ current: "", product: "Events log" });

const KIND: Record<EventView["kind"], string> = {
  "alert.new": "New official alert",
  "alert.update": "Official alert updated",
  "alert.end": "Official alert ended",
  "status.change": "Derived status changed",
  "source.failure": "Source failed",
  "source.recovery": "Source recovered",
};

function row(e: EventView): string {
  const d = e.detail as Record<string, any>;
  const ic = e.kind === "status.change" ? (d.direction === "up" ? "up" : "down")
    : e.kind.startsWith("source") ? (e.kind === "source.failure" ? "alert" : "check") : ISSUER_ICON[e.issuer ?? ""] ?? "level";
  const links = [
    d.sourceUrl ? `<a class="w-link" href="${esc(d.sourceUrl)}">Issuer page</a>` : "",
    d.rawRef ? `<a class="w-link" href="${esc(rawUrl(d.rawRef))}">Raw payload</a>` : "",
    e.theme ? `<a class="w-link" href="./theme.html?t=${esc(e.theme)}">Go to ${esc(e.theme)}</a>` : "",
    d.ruleId && d.ruleId !== "none" ? `Rule ${esc(d.ruleId)}` : "",
  ].filter(Boolean).join(" · ");
  return `<div class="w-issue" id="${esc(e.time + e.subject)}"><b style="flex:0 0 150px" class="w-s">${esc(dateTime(e.time))}</b>${icon(ic)}<div class="w-issue__body"><div class="w-row" style="gap:6px 10px">${tag(KIND[e.kind], "neutral")}${e.issuer ? tag(e.issuer, "neutral") : ""}</div><div class="w-issue__sub">${esc(e.title)}</div>${links ? `<div class="w-issue__sub w-s">${links}</div>` : ""}</div></div>`;
}

async function start() {
  try {
    const { generatedAt, events } = await load<{ generatedAt: string; events: EventView[] }>("events.json");
    setUpdated(generatedAt);
    const themes = [...new Set(events.map((e) => e.theme).filter(Boolean))] as string[];
    const issuers = [...new Set(events.map((e) => e.issuer).filter(Boolean))] as string[];
    const opt = (v: string, t = v) => `<option value="${esc(v)}">${esc(t)}</option>`;
    main.innerHTML = `<div class="page"><div><h1 class="t-heading-l" style="margin:0">Events log</h1>
<p class="w-s w-muted">Every new, updated and ended official alert, every derived status change, and every source failure and recovery in the last 7 days. The full log is on the history branch in history/_events/.</p></div>
<div class="filters">
<div><label for="f-theme">Theme</label><select class="w-select" id="f-theme">${opt("", "All themes")}${themes.map((t) => opt(t)).join("")}</select></div>
<div><label for="f-issuer">Issuer</label><select class="w-select" id="f-issuer">${opt("", "All issuers")}${issuers.map((t) => opt(t)).join("")}</select></div>
<div><label for="f-kind">Type</label><select class="w-select" id="f-kind">${opt("", "All types")}${Object.entries(KIND).map(([k, v]) => opt(k, v)).join("")}</select></div>
</div>
<section><h2 class="w-section__title" id="count"></h2><div id="rows"></div></section></div>`;
    const sel = (id: string) => document.getElementById(id) as HTMLSelectElement;
    const render = () => {
      const t = sel("f-theme").value, i = sel("f-issuer").value, k = sel("f-kind").value;
      const list = events.filter((e) => (!t || e.theme === t) && (!i || e.issuer === i) && (!k || e.kind === k));
      document.getElementById("count")!.textContent = `${list.length} event${list.length === 1 ? "" : "s"}`;
      document.getElementById("rows")!.innerHTML = list.map(row).join("") || `<p class="empty">No events match.</p>`;
    };
    ["f-theme", "f-issuer", "f-kind"].forEach((x) => sel(x).addEventListener("change", render));
    render();
    if (location.hash) document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView();
  } catch (e) {
    fail(main, e);
  }
}
start();
