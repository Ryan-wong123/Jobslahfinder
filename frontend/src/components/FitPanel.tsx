"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AiConsentDialog } from "@/components/AiConsentDialog";
import { formatDateTime } from "@/lib/api";
import { request } from "@/lib/applications";
import { isConsentRequiredError, useAiConsent } from "@/lib/consent";
import { NEEDS_RESUME, SUGGESTION_LABEL, percent, type FitCheck, type FitCheckResult } from "@/lib/fit";

/**
 * Fit check on the application page. Matching is computed on our side from the user's own resume profile; the
 * optional suggestions use AI only after the user has agreed to the AI notice. Everything shown is plain text.
 */
export function FitPanel({ applicationId, hasText }: { applicationId: number; hasText: boolean }) {
  const consent = useAiConsent();
  const [latest, setLatest] = useState<FitCheck | null>(null);
  const [result, setResult] = useState<FitCheckResult | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);

  const loadHistory = useCallback(async () => {
    try {
      const history = await request<FitCheck[]>(`/applications/${applicationId}/fit-checks`);
      setLatest(history[0] ?? null);
    } catch {
      setLatest(null);
    }
  }, [applicationId]);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  async function run(includeSuggestions: boolean) {
    setPending(true);
    setError(null);
    try {
      const response = await request<FitCheckResult>(`/applications/${applicationId}/fit-check`, {
        method: "POST",
        body: JSON.stringify({ include_suggestions: includeSuggestions })
      });
      setResult(response);
      setLatest(response);
    } catch (caught) {
      if (isConsentRequiredError(caught)) {
        setDialogOpen(true);
      } else {
        setError(caught instanceof Error ? caught.message : "Unable to run the fit check.");
      }
    } finally {
      setPending(false);
    }
  }

  function withSuggestions() {
    if (!consent.ensureConsent()) {
      setDialogOpen(true);
      return;
    }
    void run(true);
  }

  const shown: FitCheck | null = result ?? latest;
  const suggestions = shown?.suggestions ?? null;

  return (
    <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Fit check">
      <h2 className="text-lg font-semibold text-zinc-950">How well does my resume fit?</h2>
      {!hasText ? (
        <p className="mt-2 text-sm text-zinc-600">Add the job&apos;s text (edit details) to compare it with your resume.</p>
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          <button className="rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white disabled:bg-zinc-400" disabled={pending} type="button" onClick={() => run(false)}>
            Run fit check
          </button>
          <button className="rounded border border-zinc-300 bg-white px-3 py-1.5 text-sm disabled:opacity-60" disabled={pending} type="button" onClick={withSuggestions}>
            Run with AI suggestions
          </button>
        </div>
      )}

      {error ? (
        <p className="mt-3 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">
          {error}
          {error === NEEDS_RESUME ? (
            <>
              {" "}
              <Link className="underline" href="/resumes">
                Go to your resume
              </Link>
            </>
          ) : null}
        </p>
      ) : null}

      {shown ? (
        <div className="mt-4 text-sm">
          <p className="inline-block rounded bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-700">{SUGGESTION_LABEL}</p>
          <p className="mt-2 text-zinc-800">
            Match: <strong>{percent(shown.match_ratio)}</strong>{" "}
            <span className="text-zinc-500">({formatDateTime(shown.created_at)})</span>
          </p>
          {shown.matched_skills.length === 0 && shown.missing_skills.length === 0 ? (
            <p className="mt-2 text-zinc-600">No known skills were found in this posting, so there is nothing to compare.</p>
          ) : (
            <div className="mt-3 grid gap-4 sm:grid-cols-2">
              <div>
                <h3 className="font-medium text-zinc-800">Matched skills</h3>
                <ul className="mt-1 flex flex-wrap gap-1">
                  {shown.matched_skills.map((skill) => (
                    <li key={skill} className="rounded bg-teal-50 px-2 py-0.5 text-teal-900">{skill}</li>
                  ))}
                  {shown.matched_skills.length === 0 ? <li className="text-zinc-500">None</li> : null}
                </ul>
              </div>
              <div>
                <h3 className="font-medium text-zinc-800">Gaps</h3>
                <ul className="mt-1 flex flex-wrap gap-1">
                  {shown.missing_skills.map((skill) => (
                    <li key={skill} className="rounded bg-amber-50 px-2 py-0.5 text-amber-900">{skill}</li>
                  ))}
                  {shown.missing_skills.length === 0 ? <li className="text-zinc-500">None</li> : null}
                </ul>
              </div>
            </div>
          )}
          {suggestions && suggestions.length > 0 ? (
            <div className="mt-4">
              <h3 className="font-medium text-zinc-800">Suggested resume edits</h3>
              <ul className="mt-1 list-disc space-y-1 pl-5 text-zinc-800">
                {suggestions.map((item) => (
                  <li key={item} className="break-words">{item}</li>
                ))}
              </ul>
              {result?.disclaimer ? <p className="mt-2 text-xs text-zinc-500">{result.disclaimer}</p> : null}
            </div>
          ) : null}
          {result?.suggestions_unavailable ? (
            <p className="mt-3 text-zinc-600">Suggestions are not available right now. The match above is still valid.</p>
          ) : null}
        </div>
      ) : null}

      <AiConsentDialog
        open={dialogOpen}
        status={consent.status}
        onAgree={async (version) => {
          await consent.grant(version);
          setDialogOpen(false);
          void run(true);
        }}
        onDecline={() => setDialogOpen(false)}
      />
    </section>
  );
}
