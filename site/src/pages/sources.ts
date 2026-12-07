import "../styles/tokens.css";
import "../styles/bundle.css";
import "../styles/app.css";
import { ago, dateTime, esc } from "../lib/format";
import { fail, load, setUpdated, shell } from "../lib/layout";
import type { SourceHealth } from "../lib/types";
import { cadenceText, REPO, stateWords, tag } from "../lib/ui";

const main = shell({ current: "", product: "Data sources" });

async function start() {
  try {
    const { generatedAt, sources } = await load<{ generatedAt: string; sources: SourceHealth[] }>("health.json");
    setUpdated(generatedAt);
    const cards = sources.map((s) => `<section style="margin-top:8px"><h2 class="w-section__title">${esc(s.publisher)} ${s.official ? tag("Official") : tag("Third party", "neutral")}</h2>
<dl class="w-summary">
<div><dt>State</dt><dd>${stateWords(s)}</dd><dd></dd></div>
<div><dt>Last success</dt><dd>${esc(dateTime(s.lastSuccess))} (${esc(ago(s.lastSuccess))})</dd><dd></dd></div>
<div><dt>Last attempt</dt><dd>${esc(dateTime(s.lastAttempt))}${s.consecutiveFailures ? `. ${s.consecutiveFailures} failure${s.consecutiveFailures > 1 ? "s" : ""} in a row` : ""}</dd><dd></dd></div>
${s.lastError ? `<div><dt>Last error</dt><dd>${esc(s.lastError)}</dd><dd></dd></div>` : ""}
<div><dt>Cadence</dt><dd>${esc(cadenceText(s.cadenceMinutes))}. Stale after ${esc(s.staleAfterMinutes >= 1440 ? `${Math.round(s.staleAfterMinutes / 1440)} days` : `${s.staleAfterMinutes} minutes`)}.</dd><dd></dd></div>
<div><dt>Themes</dt><dd>${esc(s.themes.join(", "))}</dd><dd></dd></div>
<div><dt>Licence</dt><dd>${esc(s.licence)}</dd><dd></dd></div>
<div><dt>Attribution</dt><dd>${esc(s.attribution)}</dd><dd></dd></div>
<div><dt>Requests (last run, keys removed)</dt><dd>${s.requests.length ? `<ul class="w-list">${s.requests.map((u) => `<li class="w-s" style="word-break:break-all"><a class="w-link" href="${esc(u)}">${esc(u)}</a></li>`).join("")}</ul>` : "None yet"}</dd><dd></dd></div>
</dl></section>`).join("");
    main.innerHTML = `<div class="page"><div><h1 class="t-heading-l" style="margin:0">Data sources and licences</h1>
<p class="w-s w-muted">Official sources first. Third-party data is labelled. Each source has its own entry in <a href="https://github.com/${REPO}/blob/main/SOURCES.md">SOURCES.md</a>, with known issues and the earliest date.</p></div>${cards}</div>`;
  } catch (e) {
    fail(main, e);
  }
}
start();
