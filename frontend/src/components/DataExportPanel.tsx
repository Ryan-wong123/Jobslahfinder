"use client";

import { useState, type FormEvent } from "react";
import { FormMessage, SubmitButton, TextField } from "@/components/FormControls";
import { requestDataExport } from "@/lib/dataExport";

/** Account settings: download a copy of your own data after re-entering your password (FR-039). */
export function DataExportPanel() {
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const password = String(new FormData(form).get("password") ?? "");
    setPending(true);
    setMessage(null);
    setError(null);
    try {
      const blob = await requestDataExport(password);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "my-job-search-data.zip";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      form.reset();
      setMessage("Your download has started. Keep the file somewhere safe: it contains your personal information.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "We could not prepare your download. Please try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="rounded border border-zinc-200 bg-white p-6 shadow-sm" aria-labelledby="export-title">
      <h2 id="export-title" className="text-lg font-semibold text-zinc-950">
        Download my data
      </h2>
      <p className="mt-2 text-sm text-zinc-600">
        Get a ZIP with a readable data file (your profile, applications, notes, drafts, preparation, check-ins and
        settings) and your uploaded resumes. Enter your password to confirm it is you.
      </p>
      <form className="mt-5 max-w-sm space-y-4" method="post" onSubmit={submit}>
        <FormMessage message={error} tone="error" />
        <FormMessage message={message} tone="success" />
        <TextField label="Password" name="password" type="password" autoComplete="current-password" maxLength={128} required />
        <SubmitButton pending={pending}>Download my data</SubmitButton>
      </form>
    </section>
  );
}
