/** Mirrors specs/001-job-search-companion/contracts/api.md "Email suggestions". Dependency free so the helpers can be unit tested with node. */
export const STAGES = ["APPLIED", "INTERVIEW", "OFFER", "REJECTED", "OTHER"] as const;
export type Stage = (typeof STAGES)[number];
export const STAGE_LABELS: Record<Stage, string> = {
  APPLIED: "Application received",
  INTERVIEW: "Interview or assessment",
  OFFER: "Offer",
  REJECTED: "Not moving forward",
  OTHER: "Something else"
};
export const STATUS_LABELS: Record<string, string> = {
  SAVED: "Saved",
  APPLIED: "Applied",
  INTERVIEWING: "Interviewing",
  OFFER: "Offer",
  REJECTED: "Rejected",
  WITHDRAWN: "Withdrawn"
};
export const DISMISS_REASONS = ["WRONG_STAGE", "WRONG_APPLICATION", "NOT_JOB_RELATED"] as const;
export type DismissReason = (typeof DISMISS_REASONS)[number];
export const DISMISS_LABELS: Record<DismissReason, string> = {
  WRONG_STAGE: "The stage is wrong",
  WRONG_APPLICATION: "It is about a different job",
  NOT_JOB_RELATED: "It is not about a job application"
};

export const MAX_TEXT = 20_000;
export const MAX_EML_BYTES = 1_000_000;

export type Candidate = { application_id: number; score: number; reasons: string[] };
export type Suggestion = {
  id: number;
  predicted_stage: Stage;
  confidence: number;
  band: "confident" | "possible";
  model_version: string;
  suggested_status: string | null;
  sender_domain: string | null;
  received_on: string | null;
  excerpt: string | null;
  candidates: Candidate[];
  state: "PENDING" | "CONFIRMED" | "DISMISSED";
  confirmed_application_id: number | null;
  dismiss_reason: DismissReason | null;
  created_at: string;
  decided_at: string | null;
  is_suggestion: boolean;
  disclaimer: string;
};

export const REASON_TEXT: Record<string, string> = {
  company_in_text: "The company name appears in the email",
  company_partly_in_text: "Part of the company name appears in the email",
  sender_domain_matches_company: "The sender's address matches the company",
  title_in_text: "The job title appears in the email",
  title_partly_in_text: "Part of the job title appears in the email"
};

/** Plain-language summary of why an application was offered as a match. Unknown codes are ignored, never shown raw. */
export function reasonSentence(reasons: string[]): string {
  const known = reasons.map((r) => REASON_TEXT[r]).filter((r): r is string => typeof r === "string");
  return known.length > 0 ? known.join("; ") + "." : "A weak match.";
}

/** The wording shown for a confidence band. "possible" never pre-selects an action. */
export function bandLabel(band: Suggestion["band"]): string {
  return band === "confident" ? "Looks like" : "Might be";
}

/** Client-side limit check that mirrors the server, so the user gets an immediate message. */
export function validateText(text: string): string | null {
  if (text.trim() === "") return "Paste the text of an email.";
  if (text.length > MAX_TEXT) return `Please paste at most ${MAX_TEXT.toLocaleString("en-SG")} characters.`;
  return null;
}

export function validateFile(name: string, size: number): string | null {
  if (!name.toLowerCase().endsWith(".eml")) return "Choose an .eml file (an email saved from your mail program).";
  if (size <= 0) return "That file is empty.";
  if (size > MAX_EML_BYTES) return "That file is too large (the limit is 1 MB).";
  return null;
}

/** Application ids to offer in the picker: the server's candidates first, then the rest, without duplicates. */
export function pickerOrder(candidateIds: number[], allIds: number[]): number[] {
  const seen = new Set<number>();
  const result: number[] = [];
  for (const id of [...candidateIds, ...allIds]) {
    if (!seen.has(id)) {
      seen.add(id);
      result.push(id);
    }
  }
  return result;
}
