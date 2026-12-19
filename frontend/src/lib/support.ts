/** Mirrors specs/001-job-search-companion/contracts/api.md "Support Navigator and activity log". Dependency free so it can be unit tested with node. */
export const RESIDENCY = ["citizen", "pr", "other"] as const;
export type Residency = (typeof RESIDENCY)[number];
export const RESIDENCY_LABELS: Record<Residency, string> = { citizen: "Singapore Citizen", pr: "Permanent Resident", other: "Neither (for example a work pass holder)" };

export const END_REASONS = ["retrenched", "business_closure", "dismissed", "dismissed_illness", "resigned", "contract_ended", "still_employed", "other"] as const;
export type EndReason = (typeof END_REASONS)[number];
export const END_REASON_LABELS: Record<EndReason, string> = {
  retrenched: "I was retrenched",
  business_closure: "My employer closed down",
  dismissed: "I was dismissed",
  dismissed_illness: "My job ended because of illness, injury or an accident",
  resigned: "I resigned",
  contract_ended: "My contract ended",
  still_employed: "I am still employed, or have never worked",
  other: "Something else"
};

export type Verdict = "eligible" | "not_eligible" | "confirm_with_agency" | "unavailable";
export const VERDICT_LABELS: Record<Verdict, string> = {
  eligible: "You appear to qualify",
  not_eligible: "You do not appear to qualify",
  confirm_with_agency: "Check with the agency",
  unavailable: "Could not be checked"
};

export type SchemeResult = {
  scheme_key: string;
  name: string;
  verdict: Verdict;
  failing_condition: string | null;
  unknown_conditions: string[];
  summary: string;
  official_url: string | null;
  rules: { rule_key: string; source_url: string; verified_on: string; valid_until: string | null }[];
  max_payout_sgd?: number;
};
export type EligibilityResult = { schemes: SchemeResult[]; disclaimer: string; checked_on: string };

export const ACTIVITY_TYPES = [
  "CAREERS_FINDER_QUIZ", "CAREER_COACHING_OR_ADVISORY", "BROWSE_CAREER_CONTENT", "UPDATE_RESUME_ONLINE", "SUBMIT_JOB_APPLICATION", "REGISTER_EMPLOYMENT_AGENCY",
  "CAREER_EVENT_WORKSHOP_SEMINAR", "CAREERS_SKILLS_COMMUNITY_WORKSHOP", "NETWORK_WITH_INDUSTRY_PROFESSIONAL", "APPLY_JOB_ATTACHMENT_PROGRAMME", "ATTEND_TRAINING_COURSE",
  "EMPLOYMENT_RELATED_VOLUNTEER_PROGRAMME", "ATTEND_JOB_INTERVIEW", "OTHER"
] as const;
export type ActivityType = (typeof ACTIVITY_TYPES)[number];
export const ACTIVITY_LABELS: Record<ActivityType, string> = {
  CAREERS_FINDER_QUIZ: "Took the CareersFinder quiz",
  CAREER_COACHING_OR_ADVISORY: "Career coaching or advisory session",
  BROWSE_CAREER_CONTENT: "Browsed or subscribed to career content",
  UPDATE_RESUME_ONLINE: "Updated my resume on a job portal",
  SUBMIT_JOB_APPLICATION: "Submitted a job application",
  REGISTER_EMPLOYMENT_AGENCY: "Registered with an employment agency",
  CAREER_EVENT_WORKSHOP_SEMINAR: "Attended a career event, workshop or seminar",
  CAREERS_SKILLS_COMMUNITY_WORKSHOP: "Attended a Careers & Skills for Community workshop",
  NETWORK_WITH_INDUSTRY_PROFESSIONAL: "Networked with an industry professional",
  APPLY_JOB_ATTACHMENT_PROGRAMME: "Applied for a job attachment programme",
  ATTEND_TRAINING_COURSE: "Started a training course",
  EMPLOYMENT_RELATED_VOLUNTEER_PROGRAMME: "Joined an employment-related volunteer programme",
  ATTEND_JOB_INTERVIEW: "Attended a job interview",
  OTHER: "Other (earns no points)"
};

export type Activity = { id: number; activity_type: ActivityType; occurred_on: string; note: string | null; application_id: number | null; created_at: string };
export type SummaryItem = { activity_type: ActivityType; logged: number; counted: number | null; points: number | null; uncertain: boolean; note: string | null };
export type Summary = {
  month: string;
  points_available: boolean;
  items: SummaryItem[];
  total_points: number | null;
  target_points: number | null;
  target_met: boolean | null;
  max_payout_sgd: number | null;
  notice: string;
};

export const MAX_NOTE = 200;

/** "5,000" or "S$4,500.50" to cents; null when it is not a plain non-negative amount. Same rules as the rights check. */
export function dollarsToCents(input: string): number | null {
  const cleaned = input.trim().replace(/^S?\$/i, "").replace(/,/g, "").trim();
  if (!/^\d{1,9}(\.\d{1,2})?$/.test(cleaned)) return null;
  const [whole, fraction = ""] = cleaned.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

export function currentMonth(now: Date = new Date()): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

export function shiftMonth(month: string, delta: number): string {
  const [year, mon] = month.split("-").map(Number);
  const index = year * 12 + (mon - 1) + delta;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
}

export function pointsText(item: SummaryItem): string {
  if (item.points === null) return `${item.logged} logged`;
  const base = `${item.logged} logged, ${item.counted} counted, ${item.points} points`;
  return item.uncertain ? `${base} (check the official list)` : base;
}

export function progressText(summary: Summary): string {
  if (!summary.points_available) return "Points could not be calculated because the official points table could not be verified. Counts are shown instead.";
  if (summary.target_points === null) return `${summary.total_points} points this month. Choose which month of the scheme you are in to compare with the target.`;
  const met = summary.target_met ? "You have reached" : "You have not yet reached";
  return `${summary.total_points} of ${summary.target_points} points. ${met} this month's target. The scheme sets the payout (up to S$${summary.max_payout_sgd}).`;
}
