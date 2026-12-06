"use client";

import { useEffect, useState } from "react";
import { apiFetch, type User } from "@/lib/api";

/**
 * One-time notice for users whose saved jobs and cover letters were carried over (FR-030, T029). It shows only while
 * the server says `show_migration_notice`, and dismissing stores `users.migration_notice_dismissed_at` through
 * `PATCH /me`, so it stays gone on every device.
 */
export function MigrationNotice() {
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiFetch<User>("/me")
      .then((user) => {
        if (active) setVisible(user.show_migration_notice === true);
      })
      .catch(() => {
        if (active) setVisible(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function dismiss() {
    setError(null);
    try {
      await apiFetch<User>("/me", { method: "PATCH", body: JSON.stringify({ dismiss_migration_notice: true }) });
      setVisible(false);
    } catch {
      setError("We could not save that. Please try again.");
    }
  }

  if (!visible) return null;
  return (
    <aside className="mb-6 rounded border border-teal-200 bg-teal-50 p-4 text-sm text-teal-950" aria-label="What changed">
      <h2 className="font-semibold">Your jobs have moved to this board</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        <li>The jobs you saved are now in the Saved column, and your cover letters were kept and attached to the matching job.</li>
        <li>Your account, resume and profile are unchanged.</li>
        <li>Job recommendations have been retired, and the platform no longer collects jobs from other sites. Add jobs yourself by pasting the text or a link.</li>
      </ul>
      {error ? <p className="mt-2 text-red-700">{error}</p> : null}
      <button className="mt-3 rounded bg-zinc-950 px-3 py-1.5 font-medium text-white" type="button" onClick={dismiss}>
        Got it
      </button>
    </aside>
  );
}
