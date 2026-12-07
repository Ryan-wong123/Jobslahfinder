"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { AiConsentStatus } from "@/lib/consent";

type Props = {
  open: boolean;
  status: AiConsentStatus | null;
  onAgree: (noticeVersion: string) => Promise<void>;
  onDecline: () => void;
};

/**
 * Plain-language notice shown the first time a user tries an AI feature (FR-035). The notice text comes from the
 * server so the wording the user sees always matches the version that is stored with their consent. It is
 * rendered as a text node only.
 */
export function AiConsentDialog({ open, status, onAgree, onDecline }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  async function agree() {
    if (!status) {
      return;
    }
    setPending(true);
    setError(null);
    try {
      await onAgree(status.current_notice_version);
    } catch {
      setError("We could not save your choice. Please try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="ai-consent-title"
      className="m-auto w-full max-w-lg rounded border border-zinc-200 bg-white p-6 shadow-xl backdrop:bg-zinc-950/40"
      onCancel={(event) => {
        event.preventDefault();
        onDecline();
      }}
    >
      <h2 id="ai-consent-title" className="text-lg font-semibold text-zinc-950">
        Use AI suggestions?
      </h2>
      <p className="mt-1 text-xs text-zinc-500">
        Notice version {status?.current_notice_version ?? "..."}
      </p>
      <p className="mt-4 whitespace-pre-line text-sm leading-6 text-zinc-700">
        {status?.notice_text ?? "Loading the notice..."}
      </p>
      <p className="mt-3 text-xs text-zinc-600">
        See the{" "}
        <Link className="font-medium text-teal-700 underline" href="/privacy" target="_blank" rel="noopener">
          privacy notice
        </Link>{" "}
        for how long we keep your data.
      </p>
      {error ? (
        <p className="mt-4 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900" role="alert">
          {error}
        </p>
      ) : null}
      <div className="mt-6 flex flex-wrap justify-end gap-3">
        <button
          type="button"
          className="rounded border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-800 hover:bg-zinc-100"
          onClick={onDecline}
          disabled={pending}
        >
          Not now
        </button>
        <button
          type="button"
          className="rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 disabled:cursor-not-allowed disabled:bg-zinc-400"
          onClick={agree}
          disabled={pending || !status}
        >
          {pending ? "Saving..." : "I agree"}
        </button>
      </div>
    </dialog>
  );
}
