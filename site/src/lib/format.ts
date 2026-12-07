// Formatting. 24-hour clock, UK local time, tabular numbers.

const TZ = "Europe/London";

export function esc(s: unknown): string {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function time(iso?: string | null): string {
  if (!iso) return "unknown";
  return new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
}

export function dateTime(iso?: string | null): string {
  if (!iso) return "unknown";
  const d = new Date(iso);
  const today = new Date().toLocaleDateString("en-GB", { timeZone: TZ });
  const day = d.toLocaleDateString("en-GB", { timeZone: TZ });
  const t = time(iso);
  const midnight = t === "00:00" || (d.getUTCHours() === 0 && d.getUTCMinutes() === 0);
  if (day === today) return midnight ? "today" : `${t} today`;
  if (midnight) return d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: TZ });
  return `${t}, ${d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: TZ })}`;
}

export function longDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", {
    weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: TZ,
  });
}

export function ago(iso?: string | null, now = Date.now()): string {
  if (!iso) return "never";
  const min = Math.round((now - new Date(iso).getTime()) / 60000);
  if (min < 1) return "less than 1 min ago";
  if (min < 60) return `${min} min ago`;
  const h = Math.floor(min / 60);
  if (h < 48) return `${h} h ${min % 60} min ago`;
  return `${Math.floor(h / 24)} days ago`;
}

export function num(v: number | string | null | undefined, decimals = 0): string {
  if (v === null || v === undefined) return "No data";
  if (typeof v === "string") return v;
  return v.toLocaleString("en-GB", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

const UNIT_SPACE = new Set(["%", "°C"]);
export function withUnit(v: number | string | null | undefined, unit: string, decimals = 0): string {
  if (v === null || v === undefined) return "No data";
  const n = num(v, decimals);
  if (!unit || unit === "count" || unit === "in force") return n;
  if (UNIT_SPACE.has(unit)) return `${n}${unit}`;
  if (unit === "£/MWh") return `£${n}/MWh`;
  return `${n} ${unit}`;
}

/** Compact value for big MW numbers on tiles: 40,444 MW -> 40.4 GW. */
export function power(v: number, unit: string): string {
  if (unit === "MW" && Math.abs(v) >= 1000) return `${(v / 1000).toFixed(1)} GW`;
  return withUnit(v, unit);
}
