// Shapes of the JSON files written by pipeline/run.py (camelCase on the wire).

export type Status = "normal" | "watch" | "stressed" | "critical" | "unknown";

export interface SourceRef {
  id: string;
  publisher: string;
  url: string;
  licence: string;
  attribution: string;
  official: boolean;
}

export interface Input {
  name: string;
  value: number | string;
  unit: string;
  observedAt: string;
  source: string;
  fetchedAt?: string;
}

export interface Baseline {
  p10: number;
  p25?: number;
  p50: number;
  p75?: number;
  p90: number;
  method: string;
  years: string;
  provisional?: boolean;
  week?: number;
}

/** series/<indicator>.json, written once a day by pipeline/baselines.py. */
export interface BaselineWeek { w: number; p10: number; p25: number; p50: number; p75: number; p90: number; n: number; years: string; nYears: number; provisional: boolean }
export interface SeriesFile {
  indicator: string;
  label: string;
  unit: string;
  geography: string;
  first: string;
  last: string;
  computedAt: string;
  baseline: { method: string; years: string; weeks: BaselineWeek[] };
  /** [day, mean, min, max, count] */
  daily: [string, number, number, number, number][];
  /** ISO year -> [[week, mean], ...] */
  seasons: Record<string, [number, number][]>;
}

export interface Assessment {
  indicator: string;
  status: Status;
  ruleId: string;
  ruleText: string;
  inputs: Input[];
  threshold?: string;
  baseline?: Baseline;
  triggeredByAlerts: string[];
  reason: string;
  since: string;
  previousStatus?: Status;
  stale: boolean;
  confidenceNotes: string[];
  rulesChecked: string[];
}

export interface OfficialAlert {
  id: string;
  issuer: string;
  type: string;
  level: string;
  issuedAt: string;
  validFrom?: string;
  validTo?: string;
  areas: string[];
  issuerText: string;
  sourceUrl: string;
  rawRef: string;
  fetchedAt: string;
  sourceId: string;
}

export interface IndicatorView {
  id: string;
  label: string;
  kind: "value" | "alerts";
  unit: string;
  decimals: number;
  tooltip?: string;
  geography?: string;
  value: number | string | null;
  time?: string;
  publishedAt?: string;
  fetchedAt?: string;
  source?: SourceRef;
  sourceIds?: string[];
  stale?: boolean;
  series?: [string, number][];
  /** True when series/<id>.json exists (history and baselines). */
  history?: boolean;
  baseline?: Baseline;
  alertIds?: string[];
  assessment?: Assessment;
}

export interface SourceHealth {
  id: string;
  publisher: string;
  official: boolean;
  licence: string;
  attribution: string;
  themes: string[];
  cadenceMinutes: number;
  staleAfterMinutes: number;
  state: "fresh" | "stale" | "failed" | "never";
  lastAttempt?: string;
  lastSuccess?: string;
  lastError?: string;
  consecutiveFailures: number;
  requests: string[];
}

export interface RuleView {
  id: string;
  version: number;
  level: Status;
  plainText: string;
  rationale: string;
  rationaleSource: string;
  indicator: string;
  condition: { type: string; issuer?: string; types?: string[]; levels?: string[]; min_count?: number; op?: string; value?: number; percentile?: string };
}

export interface EventView {
  time: string;
  kind: "alert.new" | "alert.update" | "alert.end" | "status.change" | "source.failure" | "source.recovery";
  theme?: string;
  issuer?: string;
  subject: string;
  title: string;
  detail: Record<string, unknown>;
}

export interface ThemeSummary {
  id: string;
  title: string;
  icon: string;
  scope: string;
  page: boolean;
  assessment: Assessment;
  headline: IndicatorView;
  sourceIds: string[];
}

export interface Overview {
  schema: number;
  generatedAt: string;
  runId: string;
  themes: ThemeSummary[];
  statusCounts: Record<string, number>;
  alerts: OfficialAlert[];
  changes: EventView[];
  health: SourceHealth[];
  map: {
    weather: Record<string, string[]>;
    health: Record<string, { code: string; name: string; status: string }[]>;
  };
}

export interface ThemePage {
  schema: number;
  id: string;
  title: string;
  icon: string;
  scope: string;
  generatedAt: string;
  assessment: Assessment;
  indicators: IndicatorView[];
  alerts: OfficialAlert[];
  extras: Record<string, any>;
  sources: SourceHealth[];
  rules: RuleView[];
}
