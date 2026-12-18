import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";
import { FIT_BAND_LABELS, ratioText, replyText, suppressedText, weekLabel } from "../src/lib/personalInsights.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

test("a small denominator shows counts, never a percentage", () => {
  assert.equal(ratioText({ count: 2, n: 4, too_few: true, share: null }), "2 of 4 (too few to give a percentage)");
  assert.equal(ratioText({ count: 2, n: 6, too_few: false, share: 0.333 }), "33.3% (2 of 6)");
});

test("reply wording is descriptive and waits for five replies", () => {
  assert.match(replyText({ n: 1, too_few: true, days: null }), /1 application has had a reply/);
  assert.match(replyText({ n: 5, too_few: false, days: 6 }), /within 6 days/);
  assert.ok(!/will|likely|guarantee/i.test(replyText({ n: 5, too_few: false, days: 6 })));
});

test("labels and dates", () => {
  assert.deepEqual(Object.keys(FIT_BAND_LABELS), ["low", "medium", "high"]);
  assert.equal(weekLabel("2026-11-02"), "2 Nov");
});

test("suppressed admin counts never show a number", () => {
  assert.equal(suppressedText({ count: null, suppressed: true }), "fewer than 10");
  assert.equal(suppressedText({ count: 12, suppressed: false }), "12");
});

test("pages render server text as text and admin page has no content endpoints", () => {
  for (const file of ["PersonalInsightsPanel.tsx", "AdminDataPanel.tsx"]) assert.ok(!read("src", "components", file).includes("dangerouslySetInnerHTML"));
  const admin = read("src", "components", "AdminDataPanel.tsx");
  assert.ok(admin.includes("/admin/data/product-metrics") && !/["`]\/applications/.test(admin));
});
