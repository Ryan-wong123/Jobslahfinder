/** Mirrors specs/001-job-search-companion/contracts/api.md "Red-flag check". Dependency free so it can be unit tested with node. */
export const CATEGORIES = ["fee_request", "off_platform_contact", "missing_employer_identity", "pressure_wording"] as const;
export type Category = (typeof CATEGORIES)[number];
export const CATEGORY_LABELS: Record<Category, string> = {
  fee_request: "Asks for money",
  off_platform_contact: "Moves you to a private chat or personal email",
  missing_employer_identity: "Does not name the employer",
  pressure_wording: "Pushes you to act quickly"
};
export const MAX_TEXT = 20000;

export type Flag = { rule_id: string; category: Category; phrase: string; why: string };
export type RedFlagResult = {
  rules_version: string;
  flags: Flag[];
  categories: Category[];
  summary: string;
  note: string;
  is_suggestion: boolean;
};

/** Flags grouped in a fixed order so the page does not reshuffle between checks. */
export function groupFlags(flags: Flag[]): { category: Category; label: string; items: Flag[] }[] {
  return CATEGORIES.map((category) => ({ category, label: CATEGORY_LABELS[category], items: flags.filter((f) => f.category === category) })).filter((g) => g.items.length > 0);
}

export function validateText(text: string): string | null {
  if (!text.trim()) return "Paste the text of a job posting first.";
  if (text.length > MAX_TEXT) return `The text is too long. The limit is ${MAX_TEXT.toLocaleString("en-SG")} characters.`;
  if (text.includes("\u0000")) return "The text contains characters that cannot be checked.";
  return null;
}
