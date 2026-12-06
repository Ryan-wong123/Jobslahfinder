"use client";

import { useCallback, useEffect, useState } from "react";
import { AiConsentDialog } from "@/components/AiConsentDialog";
import { formatDateTime } from "@/lib/api";
import { request } from "@/lib/applications";
import { isConsentRequiredError, useAiConsent } from "@/lib/consent";
import { SUGGESTION_LABEL } from "@/lib/fit";
import {
  MAX_ANSWER_CHARS,
  NEGOTIATION_NOTE,
  answersFor,
  type InterviewPrep,
  type PracticeAnswer
} from "@/lib/interviewPrep";

/**
 * Interview preparation for one application: likely questions, practice answers with feedback, and general
 * negotiation notes. Everything is a suggestion and every string is rendered as plain text.
 */
export function InterviewPrepPanel({ applicationId, hasText }: { applicationId: number; hasText: boolean }) {
  const consent = useAiConsent();
  const [prep, setPrep] = useState<InterviewPrep | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [retry, setRetry] = useState<{ refresh: boolean } | null>(null);
  const [confirmRefresh, setConfirmRefresh] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const load = useCallback(async () => {
    try {
      setPrep(await request<InterviewPrep>(`/applications/${applicationId}/interview-prep`));
    } catch {
      setPrep(null); // 404 means none yet
    } finally {
      setLoaded(true);
    }
  }, [applicationId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function generate(refresh: boolean) {
    setPending(true);
    setError(null);
    setConfirmRefresh(false);
    try {
      setPrep(
        await request<InterviewPrep>(`/applications/${applicationId}/interview-prep${refresh ? "?refresh=true" : ""}`, {
          method: "POST"
        })
      );
    } catch (caught) {
      if (isConsentRequiredError(caught)) {
        setRetry({ refresh });
        setDialogOpen(true);
      } else {
        setError(caught instanceof Error ? caught.message : "Unable to prepare questions.");
      }
    } finally {
      setPending(false);
    }
  }

  function start() {
    if (!consent.ensureConsent()) {
      setRetry({ refresh: false });
      setDialogOpen(true);
      return;
    }
    void generate(false);
  }

  async function remove() {
    try {
      await request(`/applications/${applicationId}/interview-prep`, { method: "DELETE" });
      setPrep(null);
      setConfirmDelete(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to delete your preparation.");
    }
  }

  function onAnswered(answer: PracticeAnswer) {
    setPrep((current) => (current ? { ...current, practice_answers: [answer, ...current.practice_answers] } : current));
  }

  return (
    <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Interview preparation">
      <h2 className="text-lg font-semibold text-zinc-950">Interview preparation</h2>
      {!hasText ? (
        <p className="mt-2 text-sm text-zinc-600">Add the job&apos;s text (edit details) to get likely questions.</p>
      ) : null}
      {hasText && loaded && !prep ? (
        <div className="mt-3">
          <p className="text-sm text-zinc-600">Get likely questions for this role, practise your answers and see feedback.</p>
          <button className="mt-3 rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white disabled:bg-zinc-400" disabled={pending} type="button" onClick={start}>
            Prepare for this interview
          </button>
        </div>
      ) : null}
      {pending ? <p className="mt-3 text-sm text-zinc-600">Working on it...</p> : null}
      {error ? <p className="mt-3 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">{error}</p> : null}

      {prep ? (
        <div className="mt-4 space-y-5 text-sm">
          <p className="inline-block rounded bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-700">{SUGGESTION_LABEL}</p>
          <ol className="space-y-4">
            {prep.questions.map((question) => (
              <QuestionCard key={question.id} applicationId={applicationId} questionId={question.id} text={question.text} answers={answersFor(prep, question.id)} onAnswered={onAnswered} onConsentNeeded={() => setDialogOpen(true)} />
            ))}
          </ol>
          {prep.negotiation_notes ? (
            <div className="rounded bg-zinc-50 p-3">
              <h3 className="font-medium text-zinc-900">Negotiation notes</h3>
              <p className="mt-1 whitespace-pre-wrap break-words text-zinc-800">{prep.negotiation_notes}</p>
              <p className="mt-2 text-xs text-zinc-500">{NEGOTIATION_NOTE}</p>
            </div>
          ) : null}
          <p className="text-xs text-zinc-500">{prep.disclaimer}</p>
          <div className="flex flex-wrap gap-3">
            {confirmRefresh ? (
              <>
                <span className="text-zinc-800">Refreshing writes new questions and clears your practice answers.</span>
                <button className="rounded bg-zinc-950 px-3 py-1.5 font-medium text-white" type="button" onClick={() => generate(true)}>Refresh</button>
                <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" type="button" onClick={() => setConfirmRefresh(false)}>Keep</button>
              </>
            ) : (
              <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" disabled={pending} type="button" onClick={() => setConfirmRefresh(true)}>Refresh questions</button>
            )}
            {confirmDelete ? (
              <>
                <button className="rounded bg-red-700 px-3 py-1.5 font-medium text-white" type="button" onClick={remove}>Delete preparation</button>
                <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" type="button" onClick={() => setConfirmDelete(false)}>Keep</button>
              </>
            ) : (
              <button className="text-red-700 underline" type="button" onClick={() => setConfirmDelete(true)}>Delete</button>
            )}
          </div>
        </div>
      ) : null}

      <AiConsentDialog
        open={dialogOpen}
        status={consent.status}
        onAgree={async (version) => {
          await consent.grant(version);
          setDialogOpen(false);
          if (retry) {
            const { refresh } = retry;
            setRetry(null);
            void generate(refresh);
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

function QuestionCard({
  applicationId,
  questionId,
  text,
  answers,
  onAnswered,
  onConsentNeeded
}: {
  applicationId: number;
  questionId: number;
  text: string;
  answers: PracticeAnswer[];
  onAnswered: (answer: PracticeAnswer) => void;
  onConsentNeeded: () => void;
}) {
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setPending(true);
    setError(null);
    try {
      const answer = await request<PracticeAnswer>(`/applications/${applicationId}/interview-prep/answers`, {
        method: "POST",
        body: JSON.stringify({ question_id: questionId, answer_text: draft.trim() })
      });
      onAnswered(answer);
    } catch (caught) {
      if (isConsentRequiredError(caught)) {
        onConsentNeeded();
      } else {
        setError(caught instanceof Error ? caught.message : "Unable to get feedback.");
      }
    } finally {
      setPending(false);
    }
  }

  return (
    <li className="rounded border border-zinc-200 p-3">
      <p className="font-medium text-zinc-900">
        {questionId}. <span className="break-words">{text}</span>
      </p>
      <label className="mt-2 block">
        <span className="sr-only">Your practice answer to question {questionId}</span>
        <textarea className="w-full rounded border border-zinc-300 px-3 py-2 text-sm" rows={4} maxLength={MAX_ANSWER_CHARS} placeholder="Type a practice answer" value={draft} onChange={(event) => setDraft(event.target.value)} />
      </label>
      {error ? <p className="mt-1 text-red-700">{error}</p> : null}
      <button className="mt-2 rounded border border-zinc-300 bg-white px-3 py-1.5 disabled:opacity-60" disabled={pending || draft.trim() === ""} type="button" onClick={submit}>
        {pending ? "Getting feedback..." : answers.length > 0 ? "Get feedback on this version" : "Get feedback"}
      </button>
      <ul className="mt-3 space-y-3">
        {answers.map((answer) => (
          <li key={answer.id} className="border-l-2 border-zinc-200 pl-3">
            <p className="text-xs text-zinc-500">{formatDateTime(answer.created_at)}</p>
            <p className="whitespace-pre-wrap break-words text-zinc-700">{answer.answer_text}</p>
            {answer.feedback_text ? (
              <div className="mt-1 rounded bg-teal-50 p-2 text-teal-950">
                <p className="text-xs font-medium">{SUGGESTION_LABEL}</p>
                <p className="whitespace-pre-wrap break-words">{answer.feedback_text}</p>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </li>
  );
}
