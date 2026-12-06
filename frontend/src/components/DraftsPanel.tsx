"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AiConsentDialog } from "@/components/AiConsentDialog";
import { formatDateTime } from "@/lib/api";
import { request } from "@/lib/applications";
import { isConsentRequiredError, useAiConsent } from "@/lib/consent";
import {
  MAX_DRAFT_CHARS,
  MAX_QUESTION_CHARS,
  TONE_LABELS,
  currentText,
  type Draft,
  type DraftKind,
  type Tone
} from "@/lib/drafts";
import { NEEDS_RESUME, SUGGESTION_LABEL } from "@/lib/fit";

/**
 * Cover letters and short answers for one application. Drafts are suggestions the user edits and copies; there is no
 * control that sends or submits anything (FR-012). Every string is rendered or edited as plain text.
 */
export function DraftsPanel({ applicationId }: { applicationId: number }) {
  const consent = useAiConsent();
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [tone, setTone] = useState<Tone | "">("");
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState<DraftKind | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);

  const load = useCallback(async () => {
    try {
      setDrafts(await request<Draft[]>(`/applications/${applicationId}/drafts`));
    } catch {
      setDrafts([]);
    }
  }, [applicationId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(kind: DraftKind) {
    setPending(true);
    setError(null);
    try {
      const body: Record<string, unknown> = { kind };
      if (tone) body.tone = tone;
      if (kind === "SHORT_ANSWER") body.prompt_label = question.trim();
      const created = await request<Draft>(`/applications/${applicationId}/drafts`, {
        method: "POST",
        body: JSON.stringify(body)
      });
      setDrafts((current) => [created, ...current]);
    } catch (caught) {
      if (isConsentRequiredError(caught)) {
        setRetry(kind);
        setDialogOpen(true);
      } else {
        setError(caught instanceof Error ? caught.message : "Unable to create the draft.");
      }
    } finally {
      setPending(false);
    }
  }

  function generate(kind: DraftKind) {
    if (!consent.ensureConsent()) {
      setRetry(kind);
      setDialogOpen(true);
      return;
    }
    void create(kind);
  }

  return (
    <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Drafts">
      <h2 className="text-lg font-semibold text-zinc-950">Cover letter and short answers</h2>
      <p className="mt-1 text-sm text-zinc-600">
        Drafts are written for you to review and edit. Nothing is sent anywhere; copy the text when you are happy with it.
      </p>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div className="space-y-2 text-sm">
          <label className="block font-medium text-zinc-800">
            Tone
            <select
              className="mt-1 w-full rounded border border-zinc-300 bg-white px-3 py-2 text-sm"
              value={tone}
              onChange={(event) => setTone(event.target.value as Tone | "")}
            >
              <option value="">Default</option>
              {(Object.keys(TONE_LABELS) as Tone[]).map((key) => (
                <option key={key} value={key}>
                  {TONE_LABELS[key]}
                </option>
              ))}
            </select>
          </label>
          <button className="rounded bg-zinc-950 px-3 py-1.5 font-medium text-white disabled:bg-zinc-400" disabled={pending} type="button" onClick={() => generate("COVER_LETTER")}>
            Draft a cover letter
          </button>
        </div>
        <div className="space-y-2 text-sm">
          <label className="block font-medium text-zinc-800">
            Application question
            <input
              className="mt-1 w-full rounded border border-zinc-300 bg-white px-3 py-2 text-sm"
              maxLength={MAX_QUESTION_CHARS}
              placeholder="Why do you want this role?"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
            />
          </label>
          <button className="rounded border border-zinc-300 bg-white px-3 py-1.5 disabled:opacity-60" disabled={pending || question.trim() === ""} type="button" onClick={() => generate("SHORT_ANSWER")}>
            Draft a short answer
          </button>
        </div>
      </div>

      {pending ? <p className="mt-3 text-sm text-zinc-600">Writing your draft...</p> : null}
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

      <ul className="mt-5 space-y-4">
        {drafts.map((draft) => (
          <DraftCard
            key={draft.id}
            draft={draft}
            onChanged={(updated) => setDrafts((current) => current.map((item) => (item.id === updated.id ? updated : item)))}
            onDeleted={(id) => setDrafts((current) => current.filter((item) => item.id !== id))}
          />
        ))}
        {drafts.length === 0 ? <li className="text-sm text-zinc-500">No drafts yet.</li> : null}
      </ul>

      <AiConsentDialog
        open={dialogOpen}
        status={consent.status}
        onAgree={async (version) => {
          await consent.grant(version);
          setDialogOpen(false);
          if (retry) {
            const kind = retry;
            setRetry(null);
            void create(kind);
          }
        }}
        onDecline={() => {
          setDialogOpen(false);
          setRetry(null);
        }}
      />
    </section>
  );
}

function DraftCard({
  draft,
  onChanged,
  onDeleted
}: {
  draft: Draft;
  onChanged: (draft: Draft) => void;
  onDeleted: (id: number) => void;
}) {
  const [text, setText] = useState(currentText(draft));
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const dirty = text !== currentText(draft);

  async function save() {
    setError(null);
    setMessage(null);
    try {
      const updated = await request<Draft>(`/drafts/${draft.id}`, { method: "PATCH", body: JSON.stringify({ edited_text: text }) });
      onChanged(updated);
      setMessage("Saved.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save your edit.");
    }
  }

  async function copy() {
    setError(null);
    try {
      await navigator.clipboard.writeText(text);
      setMessage("Copied to your clipboard.");
    } catch {
      setError("Copying is not available here. Select the text and copy it yourself.");
    }
  }

  async function remove() {
    try {
      await request(`/drafts/${draft.id}`, { method: "DELETE" });
      onDeleted(draft.id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to delete this draft.");
    }
  }

  return (
    <li className="rounded border border-zinc-200 p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium text-zinc-900">
          {draft.kind === "COVER_LETTER" ? "Cover letter" : "Short answer"}
          <span className="ml-2 font-normal text-zinc-500">{formatDateTime(draft.created_at)}</span>
        </p>
        <p className="rounded bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-700">{SUGGESTION_LABEL}</p>
      </div>
      {draft.prompt_label ? <p className="mt-2 break-words text-zinc-700">Question: {draft.prompt_label}</p> : null}
      <label className="mt-3 block">
        <span className="sr-only">Draft text</span>
        <textarea
          className="w-full rounded border border-zinc-300 px-3 py-2 text-sm"
          rows={12}
          maxLength={MAX_DRAFT_CHARS}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </label>
      <p className="mt-1 text-xs text-zinc-500">{draft.disclaimer}</p>
      {error ? <p className="mt-2 text-red-700">{error}</p> : null}
      {message ? <p className="mt-2 text-teal-800" role="status">{message}</p> : null}
      <div className="mt-3 flex flex-wrap gap-2">
        <button className="rounded bg-zinc-950 px-3 py-1.5 font-medium text-white disabled:bg-zinc-400" disabled={!dirty || text.trim() === ""} type="button" onClick={save}>
          Save my edit
        </button>
        <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" type="button" onClick={copy}>
          Copy
        </button>
        <button className="rounded border border-zinc-300 bg-white px-3 py-1.5 disabled:opacity-60" disabled={text === draft.generated_text} type="button" onClick={() => setText(draft.generated_text)}>
          Back to original
        </button>
        {confirmDelete ? (
          <>
            <button className="rounded bg-red-700 px-3 py-1.5 font-medium text-white" type="button" onClick={remove}>Delete draft</button>
            <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" type="button" onClick={() => setConfirmDelete(false)}>Keep</button>
          </>
        ) : (
          <button className="text-red-700 underline" type="button" onClick={() => setConfirmDelete(true)}>Delete</button>
        )}
      </div>
    </li>
  );
}
