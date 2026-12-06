/** Mirrors specs/001-job-search-companion/contracts/api.md "Interview preparation". */
export type Question = { id: number; text: string };

export type PracticeAnswer = {
  id: number;
  question_id: number;
  answer_text: string;
  feedback_text: string | null;
  created_at: string;
  is_suggestion: boolean;
  disclaimer: string;
};

export type InterviewPrep = {
  id: number;
  application_id: number;
  questions: Question[];
  negotiation_notes: string | null;
  practice_answers: PracticeAnswer[];
  created_at: string;
  updated_at: string;
  is_suggestion: boolean;
  disclaimer: string;
};

export const MAX_ANSWER_CHARS = 4000;

/** FR-014: shown with the negotiation notes, which are general guidance and never a specific salary. */
export const NEGOTIATION_NOTE =
  "General guidance only. It does not state what this job pays or what you should ask for; check official and industry sources for ranges.";

/** Practice answers for one question, newest first (the API already returns them newest first). */
export function answersFor(prep: InterviewPrep, questionId: number): PracticeAnswer[] {
  return prep.practice_answers.filter((answer) => answer.question_id === questionId);
}
