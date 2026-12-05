"use client";

import { useState } from "react";
import { AiConsentDialog } from "@/components/AiConsentDialog";
import { FormMessage } from "@/components/FormControls";
import { consentState, useAiConsent } from "@/lib/consent";
import { formatDateTime } from "@/lib/api";

/** Account settings: see and change AI consent. Withdrawing stops future AI requests and keeps existing results. */
export function AiConsentPanel() {
  const { status, loading, error, grant, withdraw } = useAiConsent();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (loading) {
    return (
      <section className="rounded border border-zinc-200 bg-white p-6 shadow-sm">
        <p className="text-sm text-zinc-600">Loading AI settings...</p>
      </section>
    );
  }

  const state = status ? consentState(status) : "none";
  const enabled = state === "granted";

  async function turnOff() {
    if (!status) {
      return;
    }
    setPending(true);
    setMessage(null);
    setActionError(null);
    try {
      await withdraw(status.current_notice_version);
      setMessage("AI suggestions are off. Results you already have are kept.");
    } catch {
      setActionError("We could not save your choice. Please try again.");
    } finally {
      setPending(false);
    }
  }

  async function agree(noticeVersion: string) {
    await grant(noticeVersion);
    setDialogOpen(false);
    setMessage("AI suggestions are on.");
    setActionError(null);
  }

  return (
    <section className="rounded border border-zinc-200 bg-white p-6 shadow-sm" aria-labelledby="ai-settings-title">
      <h2 id="ai-settings-title" className="text-lg font-semibold text-zinc-950">
        AI suggestions
      </h2>
      <p className="mt-2 text-sm text-zinc-600">
        Fit-check tips, cover letters, short answers and interview practice use an outside AI service. They stay off
        until you agree. Everything else, including your tracker, reminders and skill match, works without it.
      </p>
      <div className="mt-4 space-y-3">
        <FormMessage message={error ?? actionError} tone="error" />
        <FormMessage message={message} tone="success" />
        {state === "outdated" ? (
          <p className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
            The notice has changed since you agreed. Please review it and agree again to keep using AI suggestions.
          </p>
        ) : null}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-zinc-900" data-testid="ai-consent-state">
              {enabled ? "On" : "Off"}
            </p>
            {enabled && status?.consented_at ? (
              <p className="text-xs text-zinc-500">
                You agreed on {formatDateTime(status.consented_at)} (notice {status.notice_version}).
              </p>
            ) : null}
            {state === "withdrawn" && status?.withdrawn_at ? (
              <p className="text-xs text-zinc-500">You turned this off on {formatDateTime(status.withdrawn_at)}.</p>
            ) : null}
          </div>
          {enabled ? (
            <button
              type="button"
              role="switch"
              aria-checked="true"
              className="rounded border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-800 hover:bg-zinc-100 disabled:cursor-not-allowed disabled:opacity-60"
              onClick={turnOff}
              disabled={pending}
            >
              {pending ? "Saving..." : "Turn off AI suggestions"}
            </button>
          ) : (
            <button
              type="button"
              role="switch"
              aria-checked="false"
              className="rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 disabled:cursor-not-allowed disabled:bg-zinc-400"
              onClick={() => setDialogOpen(true)}
              disabled={!status}
            >
              {state === "outdated" ? "Review notice" : "Turn on AI suggestions"}
            </button>
          )}
        </div>
      </div>
      <AiConsentDialog
        open={dialogOpen}
        status={status}
        onAgree={agree}
        onDecline={() => setDialogOpen(false)}
      />
    </section>
  );
}
