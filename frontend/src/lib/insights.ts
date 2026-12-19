/** Mirrors specs/001-job-search-companion/contracts/api.md "Insights" (public labour-market routes). */
export type MartOverview = {
  mart: string;
  title: string;
  description: string;
  source: string;
  source_url: string;
  available: boolean;
  refreshed_at: string | null;
  row_count: number | null;
  period: { from: string | null; to: string | null };
};

export type Overview = { marts: MartOverview[]; licence_url: string; disclaimer: string };

export type MartData = {
  mart: string;
  title: string;
  description: string;
  source: string;
  source_url: string;
  refreshed_at: string;
  row_count: number;
  returned: number;
  period: { from: string | null; to: string | null };
  columns: string[];
  rows: Record<string, string | number | boolean | null>[];
  method_note: string;
  attribution: string;
  licence_url: string;
};

/** Format a rate that arrives as a number, or a dash for a figure the publisher suppressed. */
export function formatRate(value: unknown, suffix = "%"): string {
  return typeof value === "number" && Number.isFinite(value) ? `${value.toFixed(1)}${suffix}` : "suppressed";
}

export function formatRatio(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value) ? value.toFixed(2) : "n/a";
}
