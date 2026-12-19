/**
 * Mirrors specs/001-job-search-companion/contracts/api.md "Retrenchment Rights Check". Dependency free on purpose, so the
 * money helpers can be unit tested with plain node. Money crosses the API as integer cents.
 */
export const CLAUSES = ["NONE", "AMOUNT", "UNION_AGREEMENT"] as const;
export type Clause = (typeof CLAUSES)[number];
export const CLAUSE_LABELS: Record<Clause, string> = {
  NONE: "Nothing about a retrenchment benefit",
  AMOUNT: "A stated amount in my contract",
  UNION_AGREEMENT: "A union (collective) agreement covers it"
};
export const SIZES = ["GTE10", "LT10"] as const;
export type Size = (typeof SIZES)[number];
export const SIZE_LABELS: Record<Size, string> = { GTE10: "10 or more employees", LT10: "Fewer than 10 employees" };

export const MAX_SALARY_CENTS = 10_000_000;
export const MAX_BENEFIT_CENTS = 1_000_000_000;
export const MAX_SERVICE_MONTHS = 720;
export const MAX_SAVED = 5;

export type RightsPayload = {
  years_of_service_months: number;
  monthly_salary_cents: number;
  pre_cut_monthly_salary_cents: number | null;
  offered_benefit_cents: number | null;
  contract_benefit_clause: Clause;
  contract_benefit_cents: number | null;
  company_size_band: Size;
  last_day_of_employment: string;
};

export type RuleCitation = { rule_key: string; source_url: string; verified_on: string; valid_until: string | null };
export type Unavailable = { available: false; reason: string };

export type Reference = { kind: "contract" | "union_norm" | "advisory_norm"; min_cents: number; max_cents: number; note: string };
export type RightsResult = {
  benefit: {
    basis_monthly_salary_cents: number;
    basis_note: string | null;
    mandated_by_law: boolean | null;
    governing_terms?: string;
    service_threshold: Unavailable | { available: true; min_years: number; met: boolean; explanation: string };
    norm_range_cents: { min: number; max: number } | null;
    reference: Reference | null;
    comparison: "below_norm" | "within_norm" | "above_norm" | "not_comparable";
    comparison_text: string;
    advisory_norm?: Unavailable;
    union_norm?: Unavailable;
  };
  notification: Unavailable | { available: true; applies: boolean; text: string };
  tadm:
    | Unavailable
    | { available: true; deadline: string; days_left: number; applies_to_your_situation: boolean; text: string; scope_note: string };
  other: { cpf?: string; final_pay?: string };
  next_steps: string[];
  resources: { label: string; url: string }[];
  rules: RuleCitation[];
  rules_version: string | null;
  disclaimer: string;
};

export type SavedCheck = RightsPayload & {
  id: number;
  tadm_deadline: string;
  rules_version: string;
  remind_enabled: boolean;
  reminder_due: boolean;
  created_at: string;
  result: RightsResult | null;
};

/** "5,000", "S$5,000.50" or "5000" to integer cents; null for anything that is not a plain non-negative amount. */
export function dollarsToCents(input: string): number | null {
  const cleaned = input.trim().replace(/^S?\$/i, "").replace(/,/g, "").trim();
  if (!/^\d{1,9}(\.\d{1,2})?$/.test(cleaned)) return null;
  const [whole, fraction = ""] = cleaned.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

export function formatCents(cents: number): string {
  const sign = cents < 0 ? "-" : "";
  const absolute = Math.abs(cents);
  const dollars = Math.floor(absolute / 100);
  const remainder = String(absolute % 100).padStart(2, "0");
  return `${sign}S$${dollars.toLocaleString("en-SG")}.${remainder}`;
}

export function serviceMonths(years: string, months: string): number | null {
  const y = years.trim() === "" ? 0 : Number(years);
  const m = months.trim() === "" ? 0 : Number(months);
  if (!Number.isInteger(y) || !Number.isInteger(m) || y < 0 || m < 0 || m > 11) return null;
  const total = y * 12 + m;
  return total > MAX_SERVICE_MONTHS ? null : total;
}

export const COMPARISON_LABELS: Record<RightsResult["benefit"]["comparison"], string> = {
  below_norm: "Below the figure above",
  within_norm: "Within the figure above",
  above_norm: "Above the figure above",
  not_comparable: "Not compared"
};

export function reasonText(reason: string): string {
  return reason.startsWith("rule_") ? "This part could not be checked against a verified official source. Please read the official page." : "Not available.";
}
