/** Mirrors specs/001-job-search-companion/contracts/api.md "Routine and wellbeing". */
export type Routine = {
  goal_set: boolean;
  target_per_week: number;
  nudges_enabled: boolean;
  email_reminders_enabled: boolean;
  email_opt_in_prompted: boolean;
  week_start: string;
  week_end: string;
  applied_this_week: number;
  goal_met: boolean;
  streak_weeks: number;
  streak_message: string;
  nudge: string | null;
};

export type CheckIn = { id: number; rating: number; note: string | null; created_at: string };

export const MIN_TARGET = 1;
export const MAX_TARGET = 50;
export const MAX_NOTE_CHARS = 1000;

export const RATING_LABELS: Record<number, string> = {
  1: "1 - Very hard",
  2: "2 - Hard",
  3: "3 - Okay",
  4: "4 - Good",
  5: "5 - Great"
};

/** Share of the weekly goal reached, capped at 100 for the progress bar. */
export function progressPercent(applied: number, target: number): number {
  if (target <= 0) return 0;
  return Math.min(100, Math.round((applied / target) * 100));
}
