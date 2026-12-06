import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");
const component = (name) => read("src", "components", `${name}.tsx`);

const TRACKER_FILES = [
  component("BoardPanel"),
  component("NewApplicationForm"),
  component("ApplicationDetailPanel"),
  component("ExternalLink"),
  component("EmailReminderPrompt"),
  component("AppNav"),
  read("src", "lib", "applications.ts")
].join("\n");

test("tracker routes mount their components", () => {
  for (const [route, name] of [
    [["board"], "BoardPanel"],
    [["applications", "new"], "NewApplicationForm"],
    [["applications", "[id]"], "ApplicationDetailPanel"]
  ]) {
    const page = read("src", "app", ...route, "page.tsx");
    assert.match(page, new RegExp(`import \\{ ${name} \\}`));
    assert.match(page, new RegExp(`<${name}(\\s|[>/])`));
  }
});

test("untrusted job text is only ever rendered as text", () => {
  assert.doesNotMatch(TRACKER_FILES, /dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|document\.write/);
  assert.doesNotMatch(TRACKER_FILES, /localStorage|sessionStorage/);
  assert.match(component("ApplicationDetailPanel"), /\{application\.posting_text\}/);
});

test("saved links are plain text until the user clicks through a warning", () => {
  const link = component("ExternalLink");
  assert.match(link, /rel="noopener noreferrer nofollow"/);
  assert.match(link, /target="_blank"/);
  assert.match(link, /You are leaving this site/);
  // the anchor only exists inside the confirming branch
  assert.ok(link.indexOf("confirming ?") < link.indexOf("<a"));
  assert.doesNotMatch(TRACKER_FILES, /window\.open|location\.href\s*=/);
});

test("the first-Applied email prompt starts unticked and saves an explicit choice", () => {
  const prompt = component("EmailReminderPrompt");
  assert.match(prompt, /useState\(false\)/);
  assert.match(prompt, /email_reminders_opt_in: checked/);
  for (const name of ["BoardPanel", "ApplicationDetailPanel", "NewApplicationForm"]) {
    assert.match(component(name), /email_opt_in_prompt/);
  }
});

test("duplicate warning offers the existing entry and an explicit confirm", () => {
  const form = component("NewApplicationForm");
  assert.match(form, /Open the existing entry/);
  assert.match(form, /confirm_duplicate: true/);
  assert.match(read("src", "lib", "applications.ts"), /status === 409/);
});

test("the board is the signed-in home and navigation links to it", () => {
  assert.match(component("HomeHub"), /router\.replace\("\/board"\)/);
  for (const name of ["LoginForm", "TwoFactorVerifyPanel", "TwoFactorSetupPanel"]) {
    assert.match(component(name), /router\.push\("\/board"\)/);
  }
  assert.match(read("src", "app", "layout.tsx"), /<AppNav \/>/);
  assert.match(component("AppNav"), /href: "\/board"/);
});

test("the board shows all six statuses", () => {
  const lib = read("src", "lib", "applications.ts");
  for (const status of ["SAVED", "APPLIED", "INTERVIEWING", "OFFER", "REJECTED", "WITHDRAWN"]) {
    assert.match(lib, new RegExp(`"${status}"`));
  }
});

test("the one-time migration notice reads the server flag and dismisses through PATCH /me", () => {
  const notice = component("MigrationNotice");
  assert.match(notice, /show_migration_notice === true/);
  assert.match(notice, /dismiss_migration_notice: true/);
  assert.match(notice, /method: "PATCH"/);
  assert.match(notice, /recommendations have been retired/i);
  assert.doesNotMatch(notice, /localStorage|sessionStorage|dangerouslySetInnerHTML/);
  assert.match(component("BoardPanel"), /<MigrationNotice \/>/);
});

test("fit panel and ranking label results as suggestions and render only text", () => {
  const fit = component("FitPanel");
  const ranking = component("RankingPanel");
  const lib = read("src", "lib", "fit.ts");
  assert.match(lib, /Suggestion: review before use/);
  for (const source of [fit, ranking]) {
    assert.match(source, /SUGGESTION_LABEL/);
    assert.doesNotMatch(source, /dangerouslySetInnerHTML|innerHTML/);
  }
  assert.match(fit, /include_suggestions/);
  assert.match(fit, /isConsentRequiredError/);
  assert.match(fit, /AiConsentDialog/);
  assert.match(fit, /NEEDS_RESUME/);
  assert.match(component("ApplicationDetailPanel"), /<FitPanel /);
  const page = read("src", "app", "applications", "ranking", "page.tsx");
  assert.match(page, /import \{ RankingPanel \}/);
  assert.match(page, /<RankingPanel(\s|[>/])/);
  assert.match(component("AppNav"), /\/applications\/ranking/);
});

test("drafts panel is labelled, editable, copyable and has no send or submit control", () => {
  const drafts = component("DraftsPanel");
  assert.match(drafts, /SUGGESTION_LABEL/);
  assert.match(drafts, /edited_text: text/);
  assert.match(drafts, /navigator\.clipboard\.writeText/);
  assert.match(drafts, /AiConsentDialog/);
  assert.match(drafts, /isConsentRequiredError/);
  assert.doesNotMatch(drafts, /dangerouslySetInnerHTML|innerHTML|localStorage|sessionStorage/);
  // no control that sends, submits, emails or shares a draft anywhere
  assert.doesNotMatch(drafts, /\b(Send|Submit|Email this|Share|Post to)\b/);
  assert.doesNotMatch(drafts, /mailto:|window\.open|<form/);
  assert.doesNotMatch(read("src", "lib", "drafts.ts"), /fetch\(|send|submit/i);
  assert.match(component("ApplicationDetailPanel"), /<DraftsPanel /);
});

test("interview prep panel labels suggestions, keeps notes general and renders only text", () => {
  const panel = component("InterviewPrepPanel");
  const lib = read("src", "lib", "interviewPrep.ts");
  assert.match(panel, /SUGGESTION_LABEL/);
  assert.match(panel, /NEGOTIATION_NOTE/);
  assert.match(lib, /does not state what this job pays/);
  assert.match(panel, /interview-prep\/answers/);
  assert.match(panel, /refresh=true/);
  assert.match(panel, /clears your practice answers/);
  assert.match(panel, /AiConsentDialog/);
  assert.match(panel, /isConsentRequiredError/);
  assert.doesNotMatch(panel, /dangerouslySetInnerHTML|innerHTML|localStorage|sessionStorage/);
  assert.match(component("ApplicationDetailPanel"), /<InterviewPrepPanel /);
});

test("routine page mounts the panel and keeps wording supportive and content as text", () => {
  const page = read("src", "app", "routine", "page.tsx");
  assert.match(page, /import \{ RoutinePanel \}/);
  assert.match(page, /<RoutinePanel(\s|[>/])/);
  const panel = component("RoutinePanel");
  assert.match(panel, /\/routine\/goal/);
  assert.match(panel, /\/routine\/check-ins/);
  assert.match(panel, /never stops the follow-up reminders/);
  assert.match(panel, /only you can see them/);
  assert.doesNotMatch(panel, /dangerouslySetInnerHTML|innerHTML|localStorage|sessionStorage/);
  assert.doesNotMatch(panel, /behind|falling|lazy|shame|don't give up|streak (lost|broken)/i);
  assert.match(component("AppNav"), /href: "\/routine"/);
});

test("guide pages show the notice, the review date and a click-through official link", () => {
  for (const [route, name] of [
    [["guide"], "GuideList"],
    [["guide", "[slug]"], "GuideTopicPanel"],
    [["admin", "guidance"], "AdminGuidancePanel"]
  ]) {
    const page = read("src", "app", ...route, "page.tsx");
    assert.match(page, new RegExp(`import \\{ ${name} \\}`));
    assert.match(page, new RegExp(`<${name}(\\s|[>/])`));
  }
  const topic = component("GuideTopicPanel");
  const list = component("GuideList");
  assert.match(topic, /GUIDE_NOTICE/);
  assert.match(list, /GUIDE_NOTICE/);
  assert.match(topic, /Last reviewed/);
  assert.match(topic, /<ExternalLink url=\{topic\.official_url\}/);
  assert.match(list, /href="\/roadmaps"/);
  assert.match(list, /href="\/salary-trends"/);
  assert.match(read("src", "lib", "guidance.ts"), /not legal or financial advice/);
  const admin = component("AdminGuidancePanel");
  assert.match(admin, /Overdue for review|reviewBadge/);
  assert.match(admin, /Mark reviewed today/);
  assert.match(admin, /disabled=\{!topic\.last_reviewed_on\}/);
  for (const source of [topic, list, admin]) {
    assert.doesNotMatch(source, /dangerouslySetInnerHTML|innerHTML|localStorage|sessionStorage/);
  }
  const nav = component("AppNav");
  for (const href of ["/guide", "/roadmaps", "/salary-trends"]) assert.match(nav, new RegExp(`href: "${href}"`));
});
