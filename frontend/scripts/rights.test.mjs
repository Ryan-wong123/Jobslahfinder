import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";
import { COMPARISON_LABELS, dollarsToCents, formatCents, reasonText, serviceMonths } from "../src/lib/rights.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

test("dollars become integer cents without floating point error", () => {
  assert.equal(dollarsToCents("5,000"), 500000);
  assert.equal(dollarsToCents("S$5,000.50"), 500050);
  assert.equal(dollarsToCents("$3333.33"), 333333);
  assert.equal(dollarsToCents("0.1"), 10);
  assert.equal(dollarsToCents("19.99"), 1999);
  assert.equal(dollarsToCents("0"), 0);
});

test("anything that is not a plain non-negative amount is refused", () => {
  for (const bad of ["", " ", "-5", "5.123", "abc", "1e3", "5,00,0x", "NaN", "Infinity", "1234567890", "5.", ".5", "--1", "5 000"]) {
    assert.equal(dollarsToCents(bad), null, JSON.stringify(bad));
  }
});

test("cents format as Singapore dollars", () => {
  assert.equal(formatCents(1500000), "S$15,000.00");
  assert.equal(formatCents(347222), "S$3,472.22");
  assert.equal(formatCents(5), "S$0.05");
  assert.equal(formatCents(0), "S$0.00");
});

test("service months combine years and months and reject nonsense", () => {
  assert.equal(serviceMonths("6", ""), 72);
  assert.equal(serviceMonths("2", "3"), 27);
  assert.equal(serviceMonths("", "5"), 5);
  assert.equal(serviceMonths("60", "0"), 720);
  for (const [y, m] of [["61", "0"], ["1", "12"], ["-1", "0"], ["1.5", "0"], ["x", "0"], ["0", "-3"]]) {
    assert.equal(serviceMonths(y, m), null, `${y}/${m}`);
  }
});

test("comparison labels never accuse anyone and reasons stay generic", () => {
  assert.doesNotMatch(JSON.stringify(COMPARISON_LABELS), /illegal|unlawful|violat|breach/i);
  assert.match(reasonText("rule_unverified"), /official page/);
  assert.equal(reasonText("something_else"), "Not available.");
});

test("the rights page mounts its panel and renders server text only as text", () => {
  const page = read("src", "app", "rights", "page.tsx");
  assert.match(page, /import \{ RightsPanel \}/);
  assert.match(page, /<RightsPanel(\s|[>/])/);
  const files = [read("src", "components", "RightsPanel.tsx"), read("src", "lib", "rights.ts")].join("\n");
  assert.doesNotMatch(files, /dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|document\.write|localStorage|sessionStorage/);
  assert.match(files, /Nothing is saved unless you choose to save/);
  assert.match(files, /general information, not legal advice/i);
});

test("resources open only through the click-through warning component", () => {
  const panel = read("src", "components", "RightsPanel.tsx");
  assert.match(panel, /<ExternalLink url=\{resource\.url\}/);
  assert.doesNotMatch(panel, /<a\s/);
});

test("the main navigation and home hub link to the rights check", () => {
  assert.match(read("src", "components", "AppNav.tsx"), /href: "\/rights"/);
  // the home page and dashboard list every tool from one catalogue
  assert.match(read("src", "lib", "features.ts"), /href: "\/rights"/);
  assert.match(read("src", "components", "HomeHub.tsx"), /FeatureGroups/);
  assert.match(read("src", "components", "DashboardPanel.tsx"), /FeatureGroups/);
});
