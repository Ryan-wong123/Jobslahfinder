/** Mirrors specs/001-job-search-companion/contracts/api.md "Guidance". */
export type GuideTopic = {
  slug: string;
  title: string;
  summary: string;
  official_url: string;
  last_reviewed_on: string;
  disclaimer: string;
};

export type AdminGuideTopic = {
  id: number;
  slug: string;
  title: string;
  summary: string;
  official_url: string;
  last_reviewed_on: string | null;
  published: boolean;
  next_review_due: string | null;
  overdue: boolean;
};

/** FR-021: shown on every guide page, whatever the server sends. */
export const GUIDE_NOTICE = "General information only, not legal or financial advice. Check the official page for the current rules.";

/** Today's date in Singapore as YYYY-MM-DD, the day an administrator marks a topic reviewed (FR-036). */
export function singaporeToday(now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Singapore", year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}

export function reviewBadge(topic: AdminGuideTopic): string {
  if (topic.overdue) return "Overdue for review";
  if (!topic.last_reviewed_on) return "Needs first review";
  return "Reviewed";
}
