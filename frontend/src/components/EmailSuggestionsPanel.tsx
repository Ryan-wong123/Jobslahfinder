"use client";

import { useCallback, useEffect, useState } from "react";
import { request } from "@/lib/applications";
import { getApiBaseUrl } from "@/lib/api";
import type { ApplicationPage } from "@/lib/applications";
import {
  DISMISS_LABELS,
  DISMISS_REASONS,
  STAGE_LABELS,
  STATUS_LABELS,
  bandLabel,
  pickerOrder,
  reasonSentence,
  validateFile,
  validateText,
  type DismissReason,
  type Suggestion
} from "@/lib/emailSuggestions";

type Option = { id: number; label: string };

/**
 * Paste or upload a recruiter email and get a suggestion for the matching card. Nothing changes until the user confirms. The email text is sent
 * once for analysis and not kept; only the suggestion is stored. Every string from the server is rendered as plain text.
 */
export function EmailSuggestionsPanel({ onApplied }: { onApplied: () => void }) {
  const [text, setText] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [options, setOptions] = useState<Option[]>([]);

  const load = useCallback(async () => {
    try {
      const [list, applications] = await Promise.all([
        request<{ items: Suggestion[] }>("/email-suggestions?state=PENDING&page_size=20"),
        request<ApplicationPage>("/applications?page_size=100")
      ]);
      setSuggestions(list.items);
      setOptions(applications.items.map((a) => ({ id: a.id, label: `${a.title} at ${a.company}` })));
    } catch {
      /* the board works without this panel */
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function analyse() {
    const problem = validateText(text);
    if (problem) return setError(problem);
    setPending(true);
    setError(null);
    try {
      await request<Suggestion>("/email-suggestions/analyze", { method: "POST", body: JSON.stringify({ text }) });
      setText("");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to read that email.");
    } finally {
      setPending(false);
    }
  }

  async function upload(file: File | undefined) {
    if (!file) return;
    const problem = validateFile(file.name, file.size);
    if (problem) return setError(problem);
    setPending(true);
    setError(null);
    try {
      const body = new FormData();
      body.append("file", file);
      const response = await fetch(`${getApiBaseUrl()}/email-suggestions/analyze-file`, { method: "POST", body, credentials: "include" });
      if (!response.ok) {
        const detail = (await response.json().catch(() => ({}))) as { detail?: string };
        throw new Error(typeof detail.detail === "string" ? detail.detail : "Unable to read that file.");
      }
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to read that file.");
    } finally {
      setPending(false);
    }
  }

  async function confirm(suggestion: Suggestion, applicationId: number, toStatus: string | null) {
    setError(null);
    try {
      await request(`/email-suggestions/${suggestion.id}/confirm`, {
        method: "POST",
        body: JSON.stringify(toStatus ? { application_id: applicationId, to_status: toStatus } : { application_id: applicationId })
      });
      await load();
      onApplied();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to apply that change.");
    }
  }

  async function dismiss(suggestion: Suggestion, reason: DismissReason) {
    setError(null);
    try {
      await request(`/email-suggestions/${suggestion.id}/dismiss`, { method: "POST", body: JSON.stringify({ reason }) });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to dismiss that suggestion.");
    }
  }

  return (
    <section className="mb-6 rounded border border-zinc-200 bg-white p-4" aria-label="Update from an email">
      <h2 className="text-base font-semibold text-zinc-950">Update a card from an email</h2>
      <p className="mt-1 text-xs text-zinc-600">
        Paste a recruiter or job-portal email, or choose a saved .eml file. We suggest which stage it describes; nothing changes until you confirm. The email text is
        used once and not kept.
      </p>
      {error ? <p className="mt-2 rounded border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900" role="alert">{error}</p> : null}
      <label className="mt-3 block text-sm">
        <span className="sr-only">Email text</span>
        <textarea className="h-28 w-full rounded border border-zinc-300 p-2 text-sm" maxLength={25000} placeholder="Paste the email here" value={text} onChange={(event) => setText(event.target.value)} />
      </label>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <button className="rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-60" type="button" disabled={pending} onClick={() => void analyse()}>Read this email</button>
        <label className="text-sm text-zinc-700">
          <span className="mr-2">or an .eml file</span>
          <input type="file" accept=".eml,message/rfc822" disabled={pending} onChange={(event) => void upload(event.target.files?.[0])} />
        </label>
      </div>

      {suggestions.length > 0 ? (
        <ul className="mt-4 space-y-3">
          {suggestions.map((suggestion) => (
            <SuggestionCard key={suggestion.id} suggestion={suggestion} options={options} onConfirm={confirm} onDismiss={dismiss} />
          ))}
        </ul>
      ) : null}
    </section>
  );
}

function SuggestionCard({ suggestion, options, onConfirm, onDismiss }: {
  suggestion: Suggestion;
  options: Option[];
  onConfirm: (s: Suggestion, applicationId: number, toStatus: string | null) => Promise<void>;
  onDismiss: (s: Suggestion, reason: DismissReason) => Promise<void>;
}) {
  const candidateIds = suggestion.candidates.map((c) => c.application_id);
  const ordered = pickerOrder(candidateIds, options.map((o) => o.id));
  const labelOf = (id: number) => options.find((o) => o.id === id)?.label ?? `Application ${id}`;
  const strongStatus = suggestion.suggested_status;
  // A possible suggestion pre-selects nothing; a confident one pre-selects only when exactly one application matches.
  const initial = suggestion.band === "confident" && suggestion.candidates.length === 1 ? String(suggestion.candidates[0].application_id) : "";
  const [applicationId, setApplicationId] = useState(initial);
  const [toStatus, setToStatus] = useState(suggestion.band === "confident" && strongStatus ? strongStatus : "");
  const needsStatus = strongStatus === null;
  const ready = applicationId !== "" && (!needsStatus || toStatus !== "");

  return (
    <li className="rounded border border-zinc-200 p-3 text-sm">
      <p className="font-medium text-zinc-950">
        {bandLabel(suggestion.band)}: {STAGE_LABELS[suggestion.predicted_stage]}
        <span className="ml-2 text-xs font-normal text-zinc-600">confidence {Math.round(suggestion.confidence * 100)}%</span>
      </p>
      {suggestion.excerpt ? <p className="mt-1 break-words text-zinc-700">&ldquo;{suggestion.excerpt}&rdquo;</p> : null}
      <p className="mt-1 text-xs text-zinc-500">
        {suggestion.sender_domain ? `From ${suggestion.sender_domain}. ` : ""}
        {suggestion.disclaimer}
      </p>
      {suggestion.candidates.length > 0 ? (
        <ul className="mt-2 list-disc pl-5 text-xs text-zinc-700">
          {suggestion.candidates.map((c) => <li key={c.application_id}>{labelOf(c.application_id)}: {reasonSentence(c.reasons)}</li>)}
        </ul>
      ) : <p className="mt-2 text-xs text-zinc-600">No application matched clearly. Pick one yourself.</p>}
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="text-xs text-zinc-700">
          <span className="block">Which application?</span>
          <select className="mt-1 rounded border border-zinc-300 px-2 py-1 text-sm" value={applicationId} onChange={(event) => setApplicationId(event.target.value)}>
            <option value="">Choose...</option>
            {ordered.map((id) => <option key={id} value={id}>{labelOf(id)}</option>)}
          </select>
        </label>
        <label className="text-xs text-zinc-700">
          <span className="block">Move it to</span>
          <select className="mt-1 rounded border border-zinc-300 px-2 py-1 text-sm" value={toStatus} onChange={(event) => setToStatus(event.target.value)}>
            <option value="">{needsStatus ? "Choose..." : `Suggested: ${STATUS_LABELS[strongStatus as string]}`}</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <button className="rounded bg-teal-700 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50" type="button" disabled={!ready}
          onClick={() => void onConfirm(suggestion, Number(applicationId), toStatus === "" ? null : toStatus)}>Confirm</button>
        <label className="text-xs text-zinc-700">
          <span className="block">Not right?</span>
          <select className="mt-1 rounded border border-zinc-300 px-2 py-1 text-sm" value="" onChange={(event) => event.target.value && void onDismiss(suggestion, event.target.value as DismissReason)}>
            <option value="">Dismiss because...</option>
            {DISMISS_REASONS.map((reason) => <option key={reason} value={reason}>{DISMISS_LABELS[reason]}</option>)}
          </select>
        </label>
      </div>
    </li>
  );
}
