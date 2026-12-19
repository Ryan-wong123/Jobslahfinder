import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";
import { POSITION_LABELS, changeText, dollarsToCents, formatMoney, monthsText } from "../src/lib/benchmarks.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

test("every position has a label", () => {
  assert.deepEqual(Object.keys(POSITION_LABELS).sort(), ["above_p75", "below_p25", "median_to_p75", "p25_to_median"]);
});

test("formatMoney groups thousands and shows cents only when present", () => {
  assert.equal(formatMoney(500000), "S$5,000");
  assert.equal(formatMoney(266733), "S$2,667.33");
  assert.equal(formatMoney(-100000), "-S$1,000");
  assert.equal(formatMoney(5), "S$0.05");
});

test("dollarsToCents accepts valid amounts and rejects the rest", () => {
  assert.equal(dollarsToCents("S$5,200.5"), 520050);
  assert.equal(dollarsToCents(" 12 "), 1200);
  for (const bad of ["", "abc", "-5", "1.234", "1e5", "9999999999"]) assert.equal(dollarsToCents(bad), null);
});

test("changeText and monthsText", () => {
  assert.equal(changeText(25), "25% above");
  assert.equal(changeText(-10.5), "10.5% below");
  assert.equal(changeText(0), "the same as");
  assert.equal(changeText(null), "");
  assert.equal(monthsText(1), "1 month");
  assert.equal(monthsText(6.5), "6.5 months");
});

test("the panel renders server text as text, never as raw HTML, and links stay in the page nav", () => {
  assert.ok(!read("src", "components", "BenchmarksPanel.tsx").includes("dangerouslySetInnerHTML"));
  assert.ok(read("src", "components", "AppNav.tsx").includes("/benchmarks"));
});
