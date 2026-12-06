import type { ApplicationSummary } from "@/lib/applications";

/** Mirrors specs/001-job-search-companion/contracts/api.md "Fit checks". */
export type FitCheck = {
  id: number;
  application_id: number;
  matched_skills: string[];
  missing_skills: string[];
  match_ratio: number;
  suggestions: string[] | null;
  ai_used: boolean;
  created_at: string;
};

export type FitCheckResult = FitCheck & {
  is_suggestion: boolean;
  disclaimer: string;
  suggestions_unavailable: boolean;
};

export type RankedApplication = {
  application: ApplicationSummary;
  match_ratio: number;
  matched_count: number;
  missing_count: number;
};

export type Ranking = {
  ranked: RankedApplication[];
  unranked: ApplicationSummary[];
  is_suggestion: boolean;
};

/** FR-010: the same visible label on every AI-assisted or computed suggestion. */
export const SUGGESTION_LABEL = "Suggestion: review before use";

/** Server detail for the "no extracted profile" conflict, so the UI can point to the resume page. */
export const NEEDS_RESUME = "Upload a resume first";

export function percent(ratio: number): string {
  return `${Math.round(ratio * 100)}%`;
}
