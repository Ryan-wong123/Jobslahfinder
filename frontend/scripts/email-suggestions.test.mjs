import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";
import { DISMISS_REASONS, MAX_EML_BYTES, MAX_TEXT, STAGES, STAGE_LABELS, bandLabel, pickerOrder, reasonSentence, validateFile, validateText } from "../src/lib/emailSuggestions.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

test("every stage has a plain-language label and the stages match the server", () => {
  assert.deepEqual([...STAGES], ["APPLIED", "INTERVIEW", "OFFER", "REJECTED", "OTHER"]);
  for (const stage of STAGES) assert.ok(STAGE_LABELS[stage].length > 3);
  assert.deepEqual([...DISMISS_REASONS], ["WRONG_STAGE", "WRONG_APPLICATION", "NOT_JOB_RELATED"]);
});

test("limits mirror the server so the user gets an immediate message", () => {
  assert.equal(validateText(""), "Paste the text of an email.");
  assert.equal(validateText("   \n "), "Paste the text of an email.");
  assert.equal(validateText("x"), null);
  assert.equal(validateText("x".repeat(MAX_TEXT)), null);
  assert.match(validateText("x".repeat(MAX_TEXT + 1)), /at most 20,000/);
  assert.equal(validateFile("mail.eml", 100), null);
  assert.equal(validateFile("MAIL.EML", 100), null);
  assert.match(validateFile("mail.txt", 100), /\.eml/);
  assert.match(validateFile("mail.eml", 0), /empty/);
  assert.match(validateFile("mail.eml", MAX_EML_BYTES + 1), /too large/);
  assert.equal(validateFile("mail.eml", MAX_EML_BYTES), null);
});

test("reasons are explained in words and unknown codes are never shown raw", () => {
  assert.equal(reasonSentence(["company_in_text", "title_in_text"]), "The company name appears in the email; The job title appears in the email.");
  assert.equal(reasonSentence(["<script>"]), "A weak match.");
  assert.equal(reasonSentence([]), "A weak match.");
});

test("a possible suggestion is worded as a maybe", () => {
  assert.equal(bandLabel("confident"), "Looks like");
  assert.equal(bandLabel("possible"), "Might be");
});

test("the picker lists the server's candidates first without duplicates", () => {
  assert.deepEqual(pickerOrder([5, 2], [1, 2, 3, 5, 9]), [5, 2, 1, 3, 9]);
  assert.deepEqual(pickerOrder([], [3, 1]), [3, 1]);
});

test("the panel renders server text as text, never auto-applies, and is mounted on the board", () => {
  const panel = read("src", "components", "EmailSuggestionsPanel.tsx");
  assert.doesNotMatch(panel + read("src", "lib", "emailSuggestions.ts"), /dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|document\.write|localStorage|sessionStorage/);
  assert.match(panel, /nothing changes until you confirm/i);
  assert.match(panel, /used once and not kept/);
  assert.match(panel, /\{suggestion\.disclaimer\}/);
  assert.match(panel, /pre-selects nothing/);
  assert.match(panel, /onClick=\{\(\) => void onConfirm/);
  // The only place an application is changed is the Confirm button handler, and it is a user click.
  assert.equal((panel.match(/\/confirm/g) ?? []).length, 1);
  const board = read("src", "components", "BoardPanel.tsx");
  assert.match(board, /import \{ EmailSuggestionsPanel \}/);
  assert.match(board, /<EmailSuggestionsPanel onApplied=/);
  assert.match(board, /No reply yet/);
  assert.match(board, /No reply yet is not a rejection/);
});
