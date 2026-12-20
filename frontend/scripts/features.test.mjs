import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";
import { DATA_SOURCES, DISCLAIMER, FEATURE_GROUPS, PROMISES, actionLabel, featureHrefs, hrefFor } from "../src/lib/features.ts";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

test("every tool in the catalogue has a page", () => {
  for (const href of featureHrefs()) {
    assert.ok(existsSync(join(root, "src", "app", ...href.split("/").filter(Boolean), "page.tsx")), `no page for ${href}`);
  }
});

test("the catalogue covers every product capability and has no duplicates", () => {
  const hrefs = featureHrefs();
  assert.equal(new Set(hrefs).size, hrefs.length);
  for (const required of ["/rights", "/support", "/benchmarks", "/redflags", "/board", "/applications/new", "/applications/ranking", "/insights", "/insights/me", "/resumes", "/routine", "/guide"]) {
    assert.ok(hrefs.includes(required), `${required} is missing from the catalogue`);
  }
});

test("every card has a title and a real description, and groups have an intro", () => {
  for (const group of FEATURE_GROUPS) {
    assert.ok(group.title && group.intro.length > 20 && group.features.length > 0);
    for (const feature of group.features) {
      assert.ok(feature.title.length > 3 && feature.description.length > 40, feature.title);
    }
  }
});

test("only the job market page is public; visitors are sent to register for the rest", () => {
  const publicOnes = FEATURE_GROUPS.flatMap((g) => g.features).filter((f) => f.public).map((f) => f.href);
  assert.deepEqual(publicOnes, ["/insights"]);
  const rights = FEATURE_GROUPS[0].features[0];
  assert.equal(hrefFor(rights, false), "/register");
  assert.equal(hrefFor(rights, true), "/rights");
  assert.equal(actionLabel(rights, false), "Sign up to use");
  const market = FEATURE_GROUPS.flatMap((g) => g.features).find((f) => f.href === "/insights");
  assert.equal(hrefFor(market, false), "/insights");
  assert.equal(actionLabel(market, false), "Open");
});

test("the copy never claims a posting or a rule is safe, and states the limits", () => {
  const all = JSON.stringify([FEATURE_GROUPS, PROMISES, DATA_SOURCES, DISCLAIMER]);
  assert.ok(!/\bguarantee/i.test(all.replace(/never says a posting is safe/g, "")));
  assert.match(DISCLAIMER, /not legal, financial or government advice/);
  assert.match(DISCLAIMER, /not endorsed/);
  assert.ok(PROMISES.some((p) => /No scraping/.test(p.title)));
});

test("the landing page, dashboard and navigation render server text as text and are wired up", () => {
  for (const name of ["HomeHub", "DashboardPanel", "FeatureGroups"]) assert.ok(!read("src", "components", `${name}.tsx`).includes("dangerouslySetInnerHTML"), name);
  const home = read("src", "components", "HomeHub.tsx");
  assert.match(home, /FeatureGroups/);
  assert.match(home, /insights\/labour-market\/reentry_series\?limit=1/);
  assert.match(home, /Ministry of Manpower via data\.gov\.sg/);
  assert.match(read("src", "components", "DashboardPanel.tsx"), /FeatureGroups signedIn/);
  assert.match(read("src", "components", "AppNav.tsx"), /href: "\/dashboard", label: "Home"/);
  assert.match(read("src", "app", "layout.tsx"), /Singapore Re-entry Companion/);
});
