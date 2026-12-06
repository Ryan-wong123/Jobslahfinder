"use client";

import { useState } from "react";
import { request, type ApplicationDetail } from "@/lib/applications";

/**
 * Shown once, the first time the user marks a job Applied (FR-037, T072). The box starts unticked: reminders always
 * appear in the product and email is sent only if the user ticks it.
 */
export function EmailReminderPrompt({ applicationId, onDone }: { applicationId: number; onDone: () => void }) {
  const [checked, setChecked] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setPending(true);
    setError(null);
    try {
      await request<ApplicationDetail>(`/applications/${applicationId}`, {
        method: "PATCH",
        body: JSON.stringify({ email_reminders_opt_in: checked })
      });
      onDone();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save your choice.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="rounded border border-teal-200 bg-teal-50 p-4 text-sm text-teal-950" role="dialog" aria-label="Email reminders">
      <p className="font-medium">We will remind you to follow up here in the app.</p>
      <label className="mt-3 flex items-start gap-2">
        <input type="checkbox" checked={checked} onChange={(event) => setChecked(event.target.checked)} />
        <span>
          Email me this reminder too. The email has only the job title, company, due date and a link back. You can change
          this any time.
        </span>
      </label>
      {error ? <p className="mt-2 text-red-700">{error}</p> : null}
      <div className="mt-3 flex gap-2">
        <button className="rounded bg-zinc-950 px-3 py-1.5 font-medium text-white disabled:bg-zinc-400" disabled={pending} type="button" onClick={save}>
          Save choice
        </button>
      </div>
    </div>
  );
}
