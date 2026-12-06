/** Mirrors specs/001-job-search-companion/contracts/api.md "Drafts". */
export type DraftKind = "COVER_LETTER" | "SHORT_ANSWER";
export type Tone = "FORMAL" | "FRIENDLY" | "CONCISE";

export type Draft = {
  id: number;
  application_id: number;
  kind: DraftKind;
  prompt_label: string | null;
  generated_text: string;
  edited_text: string | null;
  created_at: string;
  updated_at: string;
  is_suggestion: boolean;
  disclaimer: string;
};

export const TONE_LABELS: Record<Tone, string> = {
  FORMAL: "Formal",
  FRIENDLY: "Friendly",
  CONCISE: "Concise"
};

export const MAX_DRAFT_CHARS = 8000;
export const MAX_QUESTION_CHARS = 300;

/** What the user currently has: their saved edit if any, otherwise the original generation. */
export function currentText(draft: Draft): string {
  return draft.edited_text ?? draft.generated_text;
}
