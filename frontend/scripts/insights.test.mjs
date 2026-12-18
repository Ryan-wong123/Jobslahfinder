import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";
import { extent, linePath, niceTicks, quarterLabel, quarterValue, scaleLinear } from "../src/lib/charts.ts";
import { formatRate, formatRatio } from "../src/lib/insights.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

test("nice ticks are round, ordered and cover the data", () => {
  const ticks = niceTicks(0, 87);
  assert.deepEqual(ticks, [0, 20, 40, 60, 80, 100]);
  assert.deepEqual(niceTicks(0, 2.55), [0, 1, 2, 3]);
  assert.deepEqual(niceTicks(5, 5), [5]);
  assert.deepEqual(niceTicks(Number.NaN, 3), []);
  for (const [lo, hi] of [[0, 1], [29.3, 95.5], [0.21, 2.55], [54.9, 86.4]]) {
    const t = niceTicks(lo, hi);
    assert.ok(t[0] <= lo && t[t.length - 1] >= hi - 1e-9, `${lo}-${hi}`);
    assert.deepEqual([...t].sort((a, b) => a - b), t);
  }
});

test("linear scale maps ends and midpoint, and survives a flat domain", () => {
  const s = scaleLinear([0, 100], [10, 210]);
  assert.equal(s(0), 10);
  assert.equal(s(100), 210);
  assert.equal(s(50), 110);
  assert.equal(scaleLinear([3, 3], [0, 10])(3), 5);
});

test("a missing value breaks the line instead of being drawn as zero", () => {
  const x = (v) => v;
  const y = (v) => v;
  assert.equal(linePath([{ x: 1, y: 1 }, { x: 2, y: 2 }, { x: 3, y: null }, { x: 4, y: 4 }, { x: 5, y: 5 }], x, y), "M1.0,1.0L2.0,2.0M4.0,4.0L5.0,5.0");
  assert.equal(linePath([{ x: 1, y: null }], x, y), "");
  assert.equal(linePath([{ x: 1, y: Number.NaN }, { x: 2, y: 3 }], x, y), "M2.0,3.0");
});

test("extent ignores missing values and reports empty data", () => {
  const series = [{ id: "a", label: "a", color: "#000", points: [{ x: 1, y: 10 }, { x: 2, y: null }, { x: 3, y: 30 }] }];
  assert.deepEqual(extent(series), { x: [1, 3], y: [10, 30] });
  assert.equal(extent([]), null);
  assert.equal(extent([{ id: "b", label: "b", color: "#000", points: [{ x: 1, y: null }] }]), null);
});

test("quarters convert to evenly spaced numbers and back", () => {
  assert.equal(quarterValue("2000-Q1"), 2000);
  assert.equal(quarterValue("2026-Q3"), 2026.5);
  assert.equal(quarterValue("2026-Q5"), null);
  assert.equal(quarterValue("junk"), null);
  for (const q of ["2000-Q1", "2013-Q2", "2026-Q2", "2026-Q4"]) assert.equal(quarterLabel(quarterValue(q)), q);
  assert.ok(quarterValue("2026-Q2") > quarterValue("2026-Q1"));
});

test("rates show one decimal and suppressed figures are labelled, never zero", () => {
  assert.equal(formatRate(54.9), "54.9%");
  assert.equal(formatRate(60), "60.0%");
  assert.equal(formatRate(null), "suppressed");
  assert.equal(formatRate(undefined), "suppressed");
  assert.equal(formatRate("x"), "suppressed");
  assert.equal(formatRatio(1.4799999), "1.48");
  assert.equal(formatRatio(null), "n/a");
});

test("the insights page is public, mounts its panel and renders only text", () => {
  const page = read("src", "app", "insights", "page.tsx");
  assert.match(page, /import \{ InsightsPanel \}/);
  assert.match(page, /<InsightsPanel(\s|[>/])/);
  const files = [read("src", "components", "InsightsPanel.tsx"), read("src", "components", "LineChart.tsx"), read("src", "lib", "charts.ts"), read("src", "lib", "insights.ts")].join("\n");
  assert.doesNotMatch(files, /dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|document\.write|localStorage|sessionStorage/);
});

test("every chart is paired with its numbers, its method note, its source and the licence attribution", () => {
  const panel = read("src", "components", "InsightsPanel.tsx");
  assert.match(panel, /Show the numbers/);
  assert.match(panel, /Method and limits/);
  assert.match(panel, /Source: \{data\.source\}/);
  assert.match(panel, /Refreshed: \{data\.refreshed_at\}/);
  assert.match(panel, /\{d\.attribution\}/);
  assert.match(panel, /not available yet/);
  const chart = read("src", "components", "LineChart.tsx");
  assert.match(chart, /role="img"/);
  assert.match(chart, /<title>\{title\}<\/title>/);
});

test("the chart does not rely on colour alone (text legend) and the palette has distinct hues", async () => {
  const { PALETTE } = await import("../src/lib/charts.ts");
  assert.equal(new Set(PALETTE).size, PALETTE.length);
  assert.match(read("src", "components", "LineChart.tsx"), /figcaption/);
});
