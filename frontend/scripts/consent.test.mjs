import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { test } from "node:test";
import ts from "typescript";

const root = fileURLToPath(new URL("..", import.meta.url));
const read = (...segments) => readFileSync(join(root, ...segments), "utf8");

// Compile src/lib/consent.ts for real and run it against a stubbed apiFetch, so the request shapes are tested.
async function loadConsentModule() {
  const dir = mkdtempSync(join(tmpdir(), "consent-test-"));
  writeFileSync(join(dir, "api-stub.mjs"), "export const apiFetch = (...args) => globalThis.__apiFetch(...args);\n");
  writeFileSync(
    join(dir, "react-stub.mjs"),
    "export const useCallback = (fn) => fn; export const useEffect = () => {}; export const useState = (v) => [v, () => {}];\n"
  );
  const compiled = ts.transpileModule(read("src", "lib", "consent.ts"), {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 }
  }).outputText
    .replace('"@/lib/api"', JSON.stringify(pathToFileURL(join(dir, "api-stub.mjs")).href))
    .replace('"react"', JSON.stringify(pathToFileURL(join(dir, "react-stub.mjs")).href));
  const file = join(dir, "consent.mjs");
  writeFileSync(file, compiled);
  return import(pathToFileURL(file).href);
}

const base = {
  consented: false,
  notice_version: null,
  current_notice_version: "1.0",
  consented_at: null,
  withdrawn_at: null,
  notice_text: "notice"
};

test("consentState distinguishes never asked, granted, withdrawn and outdated", async () => {
  const { consentState } = await loadConsentModule();
  assert.equal(consentState(base), "none");
  assert.equal(consentState({ ...base, consented: true, notice_version: "1.0", consented_at: "2026-01-01T00:00:00Z" }), "granted");
  assert.equal(consentState({ ...base, notice_version: "1.0", withdrawn_at: "2026-02-01T00:00:00Z" }), "withdrawn");
  assert.equal(consentState({ ...base, notice_version: "0.9", current_notice_version: "1.0" }), "outdated");
});

test("only the exact server message counts as 'consent required'", async () => {
  const { isConsentRequiredError, AI_CONSENT_REQUIRED } = await loadConsentModule();
  assert.equal(AI_CONSENT_REQUIRED, "AI consent required");
  assert.equal(isConsentRequiredError(new Error("AI consent required")), true);
  assert.equal(isConsentRequiredError(new Error("Too many requests")), false);
  assert.equal(isConsentRequiredError("AI consent required"), false);
  assert.equal(isConsentRequiredError(null), false);
});

test("grant and withdraw send exactly the contract request", async () => {
  const { fetchAiConsent, grantAiConsent, withdrawAiConsent } = await loadConsentModule();
  const calls = [];
  globalThis.__apiFetch = async (path, options = {}) => {
    calls.push([path, options.method ?? "GET", options.body ?? null]);
    return base;
  };
  await fetchAiConsent();
  await grantAiConsent("1.0");
  await withdrawAiConsent("1.0");
  assert.deepEqual(calls[0], ["/me/ai-consent", "GET", null]);
  assert.deepEqual([calls[1][0], calls[1][1]], ["/me/ai-consent", "PUT"]);
  assert.deepEqual(JSON.parse(calls[1][2]), { consent: true, notice_version: "1.0" });
  assert.deepEqual([calls[2][0], calls[2][1]], ["/me/ai-consent", "PUT"]);
  assert.deepEqual(JSON.parse(calls[2][2]), { consent: false, notice_version: "1.0" });
});

test("a server refusal reaches the caller instead of being treated as consent", async () => {
  const { grantAiConsent } = await loadConsentModule();
  globalThis.__apiFetch = async () => {
    throw new Error("Consent notice has changed");
  };
  await assert.rejects(() => grantAiConsent("0.1"), /Consent notice has changed/);
});

test("the account page mounts the AI consent settings panel", () => {
  const page = read("src", "app", "account", "page.tsx");
  assert.match(page, /import \{ AiConsentPanel \}/);
  assert.match(page, /<AiConsentPanel(\s|[>/])/);
});

test("the consent dialog shows the server notice as text and can be declined", () => {
  const dialog = read("src", "components", "AiConsentDialog.tsx");
  assert.match(dialog, /status\?\.notice_text/);
  assert.match(dialog, /showModal\(\)/);
  assert.match(dialog, /onCancel=/);
  assert.match(dialog, /Not now/);
  assert.match(dialog, /I agree/);
  for (const source of [dialog, read("src", "components", "AiConsentPanel.tsx"), read("src", "lib", "consent.ts")]) {
    assert.doesNotMatch(source, /dangerouslySetInnerHTML|innerHTML|eval\(/);
  }
});

test("the settings panel offers on, off and re-consent and uses the shared dialog", () => {
  const panel = read("src", "components", "AiConsentPanel.tsx");
  assert.match(panel, /Turn on AI suggestions/);
  assert.match(panel, /Turn off AI suggestions/);
  assert.match(panel, /Review notice/);
  assert.match(panel, /<AiConsentDialog/);
  assert.match(panel, /Results you already have are kept/);
});
