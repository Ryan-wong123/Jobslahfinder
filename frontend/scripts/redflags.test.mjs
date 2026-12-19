import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";
import { CATEGORIES, CATEGORY_LABELS, MAX_TEXT, groupFlags, validateText } from "../src/lib/redflags.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

test("every category has a label", () => {
  assert.equal(CATEGORIES.length, 4);
  for (const c of CATEGORIES) assert.ok(CATEGORY_LABELS[c]);
});

test("flags are grouped in a fixed order and empty groups are dropped", () => {
  const flags = [
    { rule_id: "prs-01", category: "pressure_wording", phrase: "Urgent hiring", why: "w" },
    { rule_id: "fee-01", category: "fee_request", phrase: "registration fee", why: "w" }
  ];
  assert.deepEqual(groupFlags(flags).map((g) => g.category), ["fee_request", "pressure_wording"]);
  assert.deepEqual(groupFlags([]), []);
});

test("input is validated before it is sent", () => {
  assert.ok(validateText("   "));
  assert.ok(validateText("x".repeat(MAX_TEXT + 1)));
  assert.ok(validateText("a\u0000b"));
  assert.equal(validateText("A posting"), null);
});

test("the page never calls a posting good and renders server text as text", () => {
  const panel = read("src", "components", "RedFlagsPanel.tsx");
  assert.ok(!panel.includes("dangerouslySetInnerHTML"));
  assert.ok(!/\b(safe|legitimate)\b/i.test(panel.replace(/never calls a posting good/g, "")));
  assert.ok(read("src", "components", "AppNav.tsx").includes("/redflags"));
});
