import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";
import { ACTIVITY_LABELS, ACTIVITY_TYPES, END_REASONS, END_REASON_LABELS, VERDICT_LABELS, currentMonth, dollarsToCents, pointsText, progressText, shiftMonth } from "../src/lib/support.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

test("every activity type and end reason has a label, and the activity list matches the official 13 plus Other", () => {
  assert.equal(ACTIVITY_TYPES.length, 14);
  for (const t of ACTIVITY_TYPES) assert.ok(ACTIVITY_LABELS[t].length > 5);
  for (const r of END_REASONS) assert.ok(END_REASON_LABELS[r].length > 5);
  assert.deepEqual(Object.keys(VERDICT_LABELS).sort(), ["confirm_with_agency", "eligible", "not_eligible", "unavailable"]);
});

test("dollar amounts convert exactly and nonsense is refused", () => {
  assert.equal(dollarsToCents("5,000"), 500000);
  assert.equal(dollarsToCents("S$3,333.33"), 333333);
  assert.equal(dollarsToCents("31000"), 3100000);
  for (const bad of ["", "-1", "1e3", "5.123", "abc", "NaN"]) assert.equal(dollarsToCents(bad), null);
});

test("month arithmetic crosses year ends", () => {
  assert.equal(currentMonth(new Date(2026, 11, 18)), "2026-12");
  assert.equal(shiftMonth("2026-12", 1), "2027-01");
  assert.equal(shiftMonth("2027-01", -1), "2026-12");
  assert.equal(shiftMonth("2026-03", -14), "2025-01");
  assert.equal(shiftMonth("2026-06", 0), "2026-06");
});

test("points are described honestly, including when the source is inconsistent or unavailable", () => {
  assert.equal(pointsText({ activity_type: "SUBMIT_JOB_APPLICATION", logged: 7, counted: 5, points: 5, uncertain: false, note: null }), "7 logged, 5 counted, 5 points");
  assert.match(pointsText({ activity_type: "CAREER_COACHING_OR_ADVISORY", logged: 1, counted: 1, points: 4, uncertain: true, note: "x" }), /check the official list/);
  assert.equal(pointsText({ activity_type: "OTHER", logged: 2, counted: null, points: null, uncertain: false, note: null }), "2 logged");
  const base = { month: "2026-12", items: [], notice: "" };
  assert.match(progressText({ ...base, points_available: false, total_points: null, target_points: null, target_met: null, max_payout_sgd: null }), /could not be verified/);
  assert.match(progressText({ ...base, points_available: true, total_points: 12, target_points: null, target_met: null, max_payout_sgd: null }), /Choose which month/);
  assert.match(progressText({ ...base, points_available: true, total_points: 12, target_points: 10, target_met: true, max_payout_sgd: 1500 }), /12 of 10 points\. You have reached.*up to S\$1500/);
  assert.match(progressText({ ...base, points_available: true, total_points: 4, target_points: 10, target_met: false, max_payout_sgd: 1500 }), /not yet reached/);
});

test("the support page mounts its panel, renders text only and says answers are not stored", () => {
  const page = read("src", "app", "support", "page.tsx");
  assert.match(page, /import \{ SupportPanel \}/);
  assert.match(page, /<SupportPanel(\s|[>/])/);
  const files = [read("src", "components", "SupportPanel.tsx"), read("src", "lib", "support.ts")].join("\n");
  assert.doesNotMatch(files, /dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|document\.write|localStorage|sessionStorage/);
  assert.match(files, /not stored/);
  assert.match(files, /the agency decides/i);
  assert.match(read("src", "components", "SupportPanel.tsx"), /<ExternalLink url=\{scheme\.official_url\}/);
  assert.doesNotMatch(read("src", "components", "SupportPanel.tsx"), /<a\s/);
  assert.match(read("src", "components", "AppNav.tsx"), /href: "\/support"/);
});
