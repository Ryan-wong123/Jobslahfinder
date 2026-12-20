import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { test } from "node:test";

const root = fileURLToPath(new URL("..", import.meta.url));

function readProjectFile(...segments) {
  return readFileSync(join(root, ...segments), "utf8");
}

function readComponent(name) {
  return readProjectFile("src", "components", `${name}.tsx`);
}

function readPage(...segments) {
  return readProjectFile("src", "app", ...segments, "page.tsx");
}

test("all implemented frontend routes mount their expected feature components", () => {
  const routeComponents = [
    [["page"], "HomeHub"],
    [["account"], "AccountPanel"],
    [["admin"], "AdminDashboardPanel"],
    [["admin", "users", "[userId]"], "AdminUserDetailPanel"],
    [["resumes"], "ResumeWorkspace"],
    [["resumes", "[resumeId]"], "ResumeDetailPanel"],
    [["resumes", "[resumeId]", "profile"], "ExtractedProfilePanel"],
    [["resumes", "[resumeId]", "profile", "edit"], "ExtractedProfilePanel"],
    [["two-factor", "setup"], "TwoFactorSetupPanel"],
    [["two-factor", "verify"], "TwoFactorVerifyPanel"]
  ];

  for (const [route, component] of routeComponents) {
    const page = route.length === 1 && route[0] === "page" ? readPage() : readPage(...route);
    assert.match(page, new RegExp(`import \\{ ${component} \\}`));
    assert.match(page, new RegExp(`<${component}(\\s|[>/])`));
  }
});

test("two-factor pages cover setup, confirmation, challenge verification, and safe redirects", () => {
  const setupPanel = readComponent("TwoFactorSetupPanel");
  const verifyPanel = readComponent("TwoFactorVerifyPanel");

  assert.match(setupPanel, /apiFetch<TwoFactorSetup>\("\/auth\/2fa\/setup"\)/);
  assert.match(setupPanel, /QRCode\.toDataURL\(currentSetup\.provisioning_uri/);
  assert.match(setupPanel, /apiFetch<\{ message: string \}>\("\/auth\/2fa\/confirm", \{/);
  assert.match(setupPanel, /body: JSON\.stringify\(\{ code: formData\.get\("code"\) \}\)/);
  assert.match(setupPanel, /router\.push\("\/"\)/);
  assert.match(setupPanel, /autoComplete="one-time-code"/);

  assert.match(verifyPanel, /const challenge = searchParams\.get\("challenge"\)/);
  assert.match(verifyPanel, /apiFetch<\{ message: string \}>\("\/auth\/2fa\/verify", \{/);
  assert.match(verifyPanel, /challenge_token: challenge/);
  assert.match(verifyPanel, /code: formData\.get\("code"\)/);
  assert.match(verifyPanel, /Missing verification challenge\. Sign in again\./);
  assert.match(verifyPanel, /pending \|\| !challenge/);
  assert.match(verifyPanel, /router\.push\("\/"\)/);
  assert.match(verifyPanel, /autoComplete="one-time-code"/);

  assert.doesNotMatch(`${setupPanel}\n${verifyPanel}`, /localStorage|sessionStorage|dangerouslySetInnerHTML/);
});

test("account and protected user data flows call authenticated backend endpoints safely", () => {
  const accountPanel = readComponent("AccountPanel");

  assert.match(accountPanel, /apiFetch<User>\("\/me"\)/);
  assert.match(accountPanel, /apiFetch<Profile>\("\/me\/profile"\)/);
  assert.match(accountPanel, /apiFetch<Profile>\("\/me\/profile", \{/);
  assert.match(accountPanel, /apiFetch<\{ message: string \}>\("\/auth\/password-change"/);
  assert.match(accountPanel, /apiFetch<\{ message: string \}>\("\/auth\/logout", \{ method: "POST" \}\)/);
  assert.match(accountPanel, /apiFetch<\{ message: string \}>\("\/me", \{/);
  assert.match(accountPanel, /router\.replace\("\/login"\)/);
});

test("resume pages cover list, upload, detail, delete, extraction review, and extraction edit flows", () => {
  const resumeWorkspace = readComponent("ResumeWorkspace");
  const resumeDetailPanel = readComponent("ResumeDetailPanel");
  const extractedProfilePanel = readComponent("ExtractedProfilePanel");

  assert.match(resumeWorkspace, /apiFetch<ResumeListResponse>\("\/resumes"\)/);
  assert.match(resumeWorkspace, /const formData = new FormData\(\)/);
  assert.match(resumeWorkspace, /formData\.set\("file", selectedFile\)/);
  assert.match(resumeWorkspace, /apiFetch<Resume>\("\/resumes", \{/);
  assert.match(
    resumeWorkspace,
    /accept="\.pdf,\.docx,application\/pdf,application\/vnd\.openxmlformats-officedocument\.wordprocessingml\.document"/
  );
  assert.match(resumeWorkspace, /Choose a PDF or DOCX resume to upload\./);
  assert.match(resumeWorkspace, /allowedResumeTypes/);
  assert.match(resumeWorkspace, /maxResumeBytes/);
  assert.match(resumeWorkspace, /router\.push\("\/login"\)/);

  assert.match(resumeDetailPanel, /apiFetch<Resume>\(`\/resumes\/\$\{resumeId\}`\)/);
  assert.match(resumeDetailPanel, /apiFetch<ResumeExtraction>\(`\/resumes\/\$\{resumeId\}\/extraction`\)/);
  assert.match(resumeDetailPanel, /apiFetch<\{ message: string \}>\(`\/resumes\/\$\{resumeId\}`, \{ method: "DELETE" \}\)/);
  assert.match(resumeDetailPanel, /router\.push\("\/resumes"\)/);

  assert.match(extractedProfilePanel, /apiFetch<Resume>\(`\/resumes\/\$\{resumeId\}`\)/);
  assert.match(extractedProfilePanel, /apiFetch<ResumeExtraction>\(`\/resumes\/\$\{resumeId\}\/extraction`\)/);
  assert.match(extractedProfilePanel, /apiFetch<ResumeExtraction>\(`\/resumes\/\$\{resumeId\}\/extraction`, \{/);
  assert.match(extractedProfilePanel, /method: "PATCH"/);
  assert.match(extractedProfilePanel, /router\.push\("\/login"\)/);
});

test("admin dashboard flows call admin-only endpoints and include user management and audit actions", () => {
  const adminPanel = readComponent("AdminDashboardPanel");
  const adminUserDetailPanel = readComponent("AdminUserDetailPanel");

  for (const endpoint of [
    "/admin/health",
    "/admin/users?page=1&page_size=8",
    "/admin/audit-logs?page=1&page_size=10"
  ]) {
    assert.match(adminPanel, new RegExp(`apiFetch<[^>]+>\\("${endpoint.replace(/[/?]/g, "\\$&")}`));
  }
  assert.match(adminPanel, /apiFetch<User>\(`\/admin\/users\/\$\{target\.id\}`, \{/);
  assert.match(adminPanel, /body: JSON\.stringify\(\{ is_active: isActive \}\)/);
  assert.match(adminPanel, /user\?\.role !== "ADMIN"/);
  assert.match(adminPanel, /Access denied\./);
  assert.match(adminPanel, /\/admin\/audit-logs\?\$\{query\}/);
  assert.match(adminPanel, /\/admin\/users\?page=\$\{page\}&page_size=\$\{size\}/);
  assert.match(adminPanel, /Show full list/);
  assert.match(adminPanel, /Show latest only/);
  assert.match(adminPanel, /Delete account/);
  assert.match(adminPanel, /Confirm delete/);
  assert.match(adminPanel, /Erased, no actions/);
  assert.match(adminPanel, /method: "DELETE"/);
  assert.doesNotMatch(adminPanel, /loadUserDetail|selectedUser/);
  assert.match(adminPanel, /href=\{`\/admin\/users\/\$\{item\.id\}`\}\s*>\s*Details/);
  assert.match(adminPanel, /href="\/account"/);
  assert.match(adminPanel, /href="\/admin\/guidance"/);
  assert.match(adminPanel, /\["Database", health\?\.database\?\.status\]/);
  assert.match(adminPanel, /auditEventOptions/);
  assert.match(adminPanel, /Choose a valid audit event\./);
  assert.match(adminPanel, /Start date must be before end date\./);
  assert.match(adminPanel, /formatAuditAction/);
  assert.match(adminPanel, /formatAuditActor/);
  assert.match(adminPanel, /formatAuditTargetType/);
  assert.doesNotMatch(adminPanel, /risk_engine\.config_update/);
  assert.doesNotMatch(adminPanel, /risk_engine\.admin_access/);
  assert.match(adminPanel, /View Details/);

  assert.match(adminUserDetailPanel, /apiFetch<AdminUserDetail>\(`\/admin\/users\/\$\{params\.userId\}`\)/);
  assert.doesNotMatch(adminPanel, /scraping|job-sources|\/admin\/jobs/);
});

test("status page reads the API base URL", () => {
  assert.match(readPage("status"), /getApiBaseUrl\(\)/);
});

test("upload surfaces include client-side input constraints", () => {
  const resumeWorkspace = readComponent("ResumeWorkspace");

  assert.match(resumeWorkspace, /Upload a valid PDF or DOCX resume\./);
  assert.match(resumeWorkspace, /Resume must be larger than 0 bytes/);
});

test("frontend security guardrails avoid unsafe HTML rendering and browser token storage", () => {
  const sourceFiles = [
    "AccountPanel",
    "AdminDashboardPanel",
    "ExtractedProfilePanel",
    "HomeHub",
    "ResumeDetailPanel",
    "ResumeWorkspace"
  ].map(readComponent).join("\n");

  assert.doesNotMatch(sourceFiles, /dangerouslySetInnerHTML/);
  assert.doesNotMatch(sourceFiles, /localStorage|sessionStorage/);
  assert.match(readProjectFile("src", "lib", "api.ts"), /credentials: "include"/);
  assert.match(readProjectFile("src", "lib", "api.ts"), /cache: "no-store"/);
});

test("the job seeker navigation is hidden from administrators, who get their links on the admin dashboard; visitors get only a small public header", () => {
  const nav = readComponent("AppNav");
  assert.match(nav, /user\.role === "ADMIN"/);
  assert.match(nav, /if \(isAdmin\) return null;/);
  assert.doesNotMatch(nav, /\/admin/);
  // The visitor header offers only public destinations and sign-in, never the job seeker tools.
  const visitor = nav.slice(nav.indexOf("if (!signedIn)"), nav.indexOf("return (", nav.indexOf("if (!signedIn)") + 400));
  assert.match(visitor, /pathname === "\/"/);
  const visitorMarkup = nav.slice(nav.indexOf('aria-label="Site"'), nav.indexOf("</nav>", nav.indexOf('aria-label="Site"')));
  for (const href of ["/insights", "/login", "/register"]) assert.ok(visitorMarkup.includes(href), href);
  for (const tool of ["/rights", "/board", "/support", "/benchmarks", "/redflags"]) assert.ok(!visitorMarkup.includes(tool), tool);
});

