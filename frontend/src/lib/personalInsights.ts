/** Mirrors specs/001-job-search-companion/contracts/api.md "Insights" (`/insights/me`) and the admin data views. Dependency free for node tests. */
export type Ratio = { count: number; n: number; too_few: boolean; share: number | null; notice?: string };
export type PersonalInsights = {
  funnel: { saved: number; applied: number; interviewing: number; offer: number; rejected: number; withdrawn: number };
  median_days_to_first_reply: { n: number; too_few: boolean; days: number | null; notice?: string };
  no_reply_share: Ratio & { after_days: number };
  weekly_activity: { goal_per_week: number | null; weeks: { week_start: string; applied: number }[] };
  fit_vs_outcome: { bands: ({ band: "low" | "medium" | "high" } & Ratio)[]; note: string };
  notice: string;
  generated_at: string;
};

export const FIT_BAND_LABELS: Record<"low" | "medium" | "high", string> = { low: "Lower fit (under 40%)", medium: "Medium fit (40% to 69%)", high: "Higher fit (70% and over)" };

/** A share as a percentage, or the plain counts when there are too few applications to give a rate (FR-065). */
export function ratioText(ratio: Ratio): string {
  if (ratio.too_few || ratio.share === null) return `${ratio.count} of ${ratio.n} (too few to give a percentage)`;
  return `${Math.round(ratio.share * 1000) / 10}% (${ratio.count} of ${ratio.n})`;
}

export function replyText(reply: PersonalInsights["median_days_to_first_reply"]): string {
  if (reply.too_few || reply.days === null) return `${reply.n} ${reply.n === 1 ? "application has" : "applications have"} had a reply so far. A typical wait is shown once there are 5.`;
  return `Half of the replies you have had came within ${reply.days} days of applying (${reply.n} replies).`;
}

export function weekLabel(isoDate: string): string {
  const [, month, day] = isoDate.split("-");
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${Number(day)} ${names[Number(month) - 1] ?? ""}`;
}

export type Suppressed = { count: number | null; suppressed: boolean };
export function suppressedText(cell: Suppressed): string {
  return cell.suppressed || cell.count === null ? "fewer than 10" : String(cell.count);
}

export type ProductMetrics = {
  users_by_role: Record<string, Suppressed>;
  applications_by_status: Record<string, Suppressed>;
  email_suggestions_by_state: Record<string, Suppressed>;
  totals: Record<string, Suppressed>;
  min_group_size: number;
  note: string;
};
