"use client";

import { useState } from "react";
import { request } from "@/lib/applications";
import { MAX_TEXT, groupFlags, validateText, type RedFlagResult } from "@/lib/redflags";

/**
 * Posting warning-sign check. The pasted text is sent once to be checked against a fixed rule set and is not stored. Every flag shows the phrase
 * that matched and why it matters. All text is rendered as text, never as HTML. The page never calls a posting good.
 */
export function RedFlagsPanel() {
  const [text, setText] = useState("");
  const [result, setResult] = useState<RedFlagResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    setResult(null);
    const problem = validateText(text);
    if (problem) return setError(problem);
    setError(null);
    setBusy(true);
    try {
      setResult(await request<RedFlagResult>("/redflags/check", { method: "POST", body: JSON.stringify({ text }) }));
    } catch {
      setError("The check could not be completed. Please sign in and try again.");
    } finally {
      setBusy(false);
    }
  }

  const groups = result ? groupFlags(result.flags) : [];
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-zinc-900">Check a posting for warning signs</h1>
        <p className="mt-1 text-sm text-zinc-600">
          Paste the text of a job posting. This looks for four kinds of wording: asking for money, moving you to a private chat or personal email, not naming the employer,
          and pushing you to act quickly. It is a suggestion based on wording only. Your text is not saved, and no links are opened.
        </p>
      </header>
      <label className="block text-sm font-medium" htmlFor="posting">Posting text</label>
      <textarea id="posting" className="h-56 w-full rounded-md border border-zinc-300 p-3 text-sm" maxLength={MAX_TEXT} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="flex items-center gap-3">
        <button type="button" disabled={busy} onClick={run} className="rounded-md bg-zinc-900 px-4 py-2 text-sm text-white disabled:opacity-60">{busy ? "Checking..." : "Check"}</button>
        <span className="text-xs text-zinc-500">{text.length.toLocaleString("en-SG")} of {MAX_TEXT.toLocaleString("en-SG")} characters</span>
      </div>
      {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}
      {result && (
        <section aria-live="polite" className="space-y-4">
          <h2 className="text-lg font-semibold">{result.summary}</h2>
          {groups.map((group) => (
            <div key={group.category}>
              <h3 className="font-semibold">{group.label}</h3>
              <ul className="mt-1 space-y-2">
                {group.items.map((flag) => (
                  <li key={`${flag.rule_id}-${flag.phrase}`} className="rounded-md border border-zinc-200 p-3 text-sm">
                    <p>Matched: <q className="font-mono">{flag.phrase}</q></p>
                    <p className="mt-1 text-zinc-700">{flag.why}</p>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <p className="text-sm text-zinc-600">{result.note}</p>
          <p className="text-xs text-zinc-500">Suggestion only, from a fixed set of rules ({result.rules_version}). Real postings can trigger these rules and scams can avoid them. If you were asked to pay, you can report it to the Singapore Police Force.</p>
        </section>
      )}
    </div>
  );
}
