// Page shell: SkipLink, Header, ServiceNavigation, main, Footer.
import { dateTime, esc } from "./format";
import { REPO } from "./ui";

/** Every theme in config/themes.yaml, in the same order. tests/test_pipeline.py checks that none is missing. */
export const THEME_NAV: [string, string][] = [
  ["electricity", "Electricity"],
  ["gas", "Gas"],
  ["water", "Water"],
  ["weather", "Weather"],
  ["rail", "Rail"],
  ["fuel", "Road fuel"],
  ["transport", "Flights and shipping"],
  ["economy", "Economy"],
];

const NAV: [string, string][] = [
  ["Overview", "./index.html"],
  ...THEME_NAV.map(([id, name]): [string, string] => [name, `./theme.html?t=${id}`]),
];

export const DATA_BASE: string = import.meta.env.VITE_DATA_BASE ?? "./data";

export async function load<T>(path: string): Promise<T> {
  const r = await fetch(`${DATA_BASE}/${path}`, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return (await r.json()) as T;
}

export function shell(opts: { current: string; product: string; updated?: string }): HTMLElement {
  const nav = NAV.map(([name, href]) =>
    `<a href="${href}"${name === opts.current ? ' aria-current="page"' : ""}>${name}</a>`).join("");
  document.body.innerHTML = `<a class="w-skip" href="#main">Skip to main content</a>
<header class="w-header"><div class="w-header__in"><div class="w-header__id"><a class="w-header__logo" href="./index.html">What’s the situation?</a><span class="w-header__product">${esc(opts.product)}</span></div><div class="w-header__meta" id="updated">${opts.updated ? `Updated ${esc(dateTime(opts.updated))}` : "Loading data"}</div></div></header>
<nav class="w-servnav" aria-label="Pages"><div class="w-servnav__in">${nav}</div></nav>
<main id="main" tabindex="-1"></main>
<footer class="w-footer"><ul class="w-footer__links"><li><a href="./sources.html">Data sources and licences</a></li><li><a href="./log.html">Events log</a></li><li><a href="https://github.com/${REPO}/blob/main/config/rules.yaml">Status rules</a></li><li><a href="https://github.com/${REPO}">Source code</a></li></ul>
<div class="w-muted">Personal dashboard for Great Britain. Not an official service. Data from Elexon, NESO, National Gas Transmission, the Environment Agency, the Met Office, UKHSA, DESNZ, the Bank of England and TfL, used under their licences (see Data sources). Contains public sector information licensed under the Open Government Licence v3.0. Boundary data: ONS, Open Government Licence v3.0.</div></footer>`;
  return document.getElementById("main")!;
}

export function setUpdated(iso: string): void {
  const el = document.getElementById("updated");
  if (el) el.textContent = `Updated ${dateTime(iso)}`;
}

export function fail(main: HTMLElement, err: unknown): void {
  main.innerHTML = `<div class="page"><div class="w-card w-banner" role="alert" aria-labelledby="err"><span class="w-label" id="err">Important</span><p>The dashboard data could not be loaded. ${esc(String(err))}. The collection workflow may not have run yet.</p></div></div>`;
}
