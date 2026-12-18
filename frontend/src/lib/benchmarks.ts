/** Mirrors specs/001-job-search-companion/contracts/api.md "Benchmarks, offer and runway". Dependency free so it can be unit tested with node. */
export type Position = "below_p25" | "p25_to_median" | "median_to_p75" | "above_p75";
export const POSITION_LABELS: Record<Position, string> = {
  below_p25: "Below the 25th percentile",
  p25_to_median: "Between the 25th percentile and the median",
  median_to_p75: "Between the median and the 75th percentile",
  above_p75: "At or above the 75th percentile"
};

export type Benchmark = {
  position: Position;
  versus_median_pct: number | null;
  p25_cents: number;
  median_cents: number;
  p75_cents: number;
  occupation: string;
  dataset_year: number;
  refreshed_at: string | null;
  coverage_note: string;
  notice: string;
  explanation: string;
};

export type Cpf =
  | { available: false; reason: string; message: string }
  | {
      available: true;
      subject_wage_cents: number;
      ceiling_applied: boolean;
      employee_cents: number;
      employer_cents: number;
      total_cents: number;
      take_home_before_tax_cents: number;
      assumptions: string[];
      rules: { rule_key: string; source_url: string; verified_on: string }[];
    };

export type OfferResult = {
  offer_gross_monthly_cents: number;
  previous_gross_monthly_cents: number | null;
  change_pct: number | null;
  change_cents: number | null;
  cpf: Cpf;
  previous_cpf: Cpf | null;
  take_home_change_cents: number | null;
  benchmark?: Benchmark;
};

export type RunwayResult = {
  months: number | null;
  months_including_cpf: number | null;
  no_drawdown: boolean;
  net_monthly_spend_cents: number;
  assumptions: string[];
  message?: string;
};

export function formatMoney(cents: number): string {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  const dollars = Math.trunc(abs / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const rest = abs % 100;
  return `${sign}S$${dollars}${rest ? "." + String(rest).padStart(2, "0") : ""}`;
}

/** Whole dollars or dollars and cents typed by the user, as cents; null when it is not a valid amount. */
export function dollarsToCents(input: string): number | null {
  const cleaned = input.trim().replace(/^S?\$/i, "").replace(/,/g, "").trim();
  if (!/^\d{1,9}(\.\d{1,2})?$/.test(cleaned)) return null;
  const [whole, fraction = ""] = cleaned.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

export function changeText(pct: number | null): string {
  if (pct === null) return "";
  if (pct === 0) return "the same as";
  return `${Math.abs(pct)}% ${pct > 0 ? "above" : "below"}`;
}

export function monthsText(months: number | null): string {
  if (months === null) return "";
  return `${months} month${months === 1 ? "" : "s"}`;
}
