"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { EmailReminderPrompt } from "@/components/EmailReminderPrompt";
import {
  AuthRequiredError,
  DuplicateError,
  STATUSES,
  STATUS_LABELS,
  blankToNull,
  request,
  type ApplicationDetail,
  type ApplicationInput,
  type ApplicationStatus
} from "@/lib/applications";

const fieldClass = "mt-2 w-full rounded border border-zinc-300 bg-white px-3 py-2 text-sm";

/** Add a job by pasting its text, keeping a link as a plain reference, or typing the details. Nothing is fetched. */
export function NewApplicationForm() {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [duplicateId, setDuplicateId] = useState<number | null>(null);
  const [pendingInput, setPendingInput] = useState<ApplicationInput | null>(null);
  const [created, setCreated] = useState<ApplicationDetail | null>(null);

  async function submit(input: ApplicationInput) {
    setPending(true);
    setError(null);
    try {
      const result = await request<ApplicationDetail>("/applications", { method: "POST", body: JSON.stringify(input) });
      if (result.email_opt_in_prompt) {
        setCreated(result);
      } else {
        router.push(`/applications/${result.id}`);
      }
    } catch (caught) {
      if (caught instanceof DuplicateError) {
        setDuplicateId(caught.existingId);
        setPendingInput(input);
      } else if (caught instanceof AuthRequiredError) {
        router.push("/login");
      } else {
        setError(caught instanceof Error ? caught.message : "Unable to save this job.");
      }
    } finally {
      setPending(false);
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "");
    setDuplicateId(null);
    void submit({
      title: text("title").trim(),
      company: text("company").trim(),
      link_url: blankToNull(text("link_url")),
      posting_text: blankToNull(text("posting_text")),
      location: blankToNull(text("location")),
      salary_text: blankToNull(text("salary_text")),
      source_label: blankToNull(text("source_label")),
      status: text("status") as ApplicationStatus
    });
  }

  if (created) {
    return (
      <div className="max-w-xl space-y-4">
        <p className="text-sm text-zinc-700">Saved as Applied.</p>
        <EmailReminderPrompt applicationId={created.id} onDone={() => router.push(`/applications/${created.id}`)} />
      </div>
    );
  }

  return (
    <form className="max-w-2xl space-y-5" onSubmit={onSubmit}>
      <h1 className="text-2xl font-semibold text-zinc-950">Add a job</h1>
      <p className="text-sm text-zinc-600">
        Paste the posting text, keep the link as a reference, or type the details yourself. We never open the link.
      </p>

      {duplicateId !== null ? (
        <div className="rounded border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900" role="alert">
          <p>You already track a job with the same link, or the same title and company.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Link className="rounded bg-zinc-950 px-3 py-1.5 font-medium text-white" href={`/applications/${duplicateId}`}>
              Open the existing entry
            </Link>
            <button
              className="rounded border border-zinc-300 bg-white px-3 py-1.5"
              disabled={pending}
              type="button"
              onClick={() => pendingInput && void submit({ ...pendingInput, confirm_duplicate: true })}
            >
              Add it anyway
            </button>
          </div>
        </div>
      ) : null}

      <label className="block text-sm font-medium text-zinc-800">
        Job title
        <input className={fieldClass} name="title" required maxLength={200} />
      </label>
      <label className="block text-sm font-medium text-zinc-800">
        Company
        <input className={fieldClass} name="company" required maxLength={200} />
      </label>
      <label className="block text-sm font-medium text-zinc-800">
        Link (optional, https only)
        <input className={fieldClass} name="link_url" type="url" maxLength={2048} placeholder="https://" />
      </label>
      <label className="block text-sm font-medium text-zinc-800">
        Posting text (optional)
        <textarea className={fieldClass} name="posting_text" rows={8} maxLength={20000} />
      </label>
      <div className="grid gap-4 sm:grid-cols-3">
        <label className="block text-sm font-medium text-zinc-800">
          Location
          <input className={fieldClass} name="location" maxLength={120} />
        </label>
        <label className="block text-sm font-medium text-zinc-800">
          Salary
          <input className={fieldClass} name="salary_text" maxLength={120} />
        </label>
        <label className="block text-sm font-medium text-zinc-800">
          Where you found it
          <input className={fieldClass} name="source_label" maxLength={80} />
        </label>
      </div>
      <label className="block text-sm font-medium text-zinc-800">
        Status
        <select className={fieldClass} name="status" defaultValue="SAVED">
          {STATUSES.map((status) => (
            <option key={status} value={status}>
              {STATUS_LABELS[status]}
            </option>
          ))}
        </select>
      </label>
      {error ? <p className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p> : null}
      <button className="rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white disabled:bg-zinc-400" disabled={pending} type="submit">
        {pending ? "Saving..." : "Save job"}
      </button>
    </form>
  );
}
