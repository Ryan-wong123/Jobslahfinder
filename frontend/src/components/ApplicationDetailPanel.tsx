"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { formatDate, formatDateTime } from "@/lib/api";
import { EmailReminderPrompt } from "@/components/EmailReminderPrompt";
import { ExternalLink } from "@/components/ExternalLink";
import { DraftsPanel } from "@/components/DraftsPanel";
import { FitPanel } from "@/components/FitPanel";
import { InterviewPrepPanel } from "@/components/InterviewPrepPanel";
import {
  AuthRequiredError,
  STATUSES,
  STATUS_LABELS,
  blankToNull,
  fromLocalInputValue,
  request,
  toLocalInputValue,
  type ApplicationDetail,
  type ApplicationEvent,
  type ApplicationStatus
} from "@/lib/applications";

const inputClass = "mt-1 w-full rounded border border-zinc-300 bg-white px-3 py-2 text-sm";

function describe(event: ApplicationEvent): string {
  switch (event.kind) {
    case "STATUS_CHANGE":
      return `Moved from ${event.from_status ? STATUS_LABELS[event.from_status] : "?"} to ${event.to_status ? STATUS_LABELS[event.to_status] : "?"}`;
    case "REMINDER_SENT":
      return "Follow-up reminder";
    case "INTERVIEW_SET":
      return "Interview date set";
    default:
      return "Note";
  }
}

/** Application detail. Every user or posting string is a text node (React escapes it); nothing is parsed as HTML. */
export function ApplicationDetailPanel({ applicationId }: { applicationId: number }) {
  const router = useRouter();
  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [prompt, setPrompt] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const load = useCallback(async () => {
    try {
      setApplication(await request<ApplicationDetail>(`/applications/${applicationId}`));
      setError(null);
    } catch (caught) {
      if (caught instanceof AuthRequiredError) {
        router.push("/login");
        return;
      }
      setApplication(null);
      setError(caught instanceof Error ? caught.message : "Unable to load this job.");
    } finally {
      setLoading(false);
    }
  }, [applicationId, router]);

  useEffect(() => {
    void load();
  }, [load]);

  async function patch(body: Record<string, unknown>) {
    setError(null);
    try {
      const updated = await request<ApplicationDetail>(`/applications/${applicationId}`, {
        method: "PATCH",
        body: JSON.stringify(body)
      });
      if (updated.email_opt_in_prompt) setPrompt(true);
      setApplication(updated);
      return true;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save your change.");
      return false;
    }
  }

  async function addNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = String(new FormData(form).get("note") ?? "").trim();
    if (!body) return;
    try {
      await request(`/applications/${applicationId}/notes`, { method: "POST", body: JSON.stringify({ body }) });
      form.reset();
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to add the note.");
    }
  }

  async function saveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const text = (name: string) => String(form.get(name) ?? "");
    const saved = await patch({
      title: text("title").trim(),
      company: text("company").trim(),
      link_url: blankToNull(text("link_url")),
      posting_text: blankToNull(text("posting_text")),
      location: blankToNull(text("location")),
      salary_text: blankToNull(text("salary_text")),
      source_label: blankToNull(text("source_label"))
    });
    if (saved) setEditing(false);
  }

  async function remove() {
    try {
      await request(`/applications/${applicationId}`, { method: "DELETE" });
      router.push("/board");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to delete this job.");
    }
  }

  if (loading) return <p className="text-sm text-zinc-600">Loading...</p>;
  if (!application) {
    return (
      <div>
        <p className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error ?? "Not found"}</p>
        <Link className="mt-4 inline-block text-sm underline" href="/board">
          Back to your board
        </Link>
      </div>
    );
  }

  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_340px]">
      <div className="space-y-6">
        <Link className="text-sm text-teal-800 underline" href="/board">
          Back to your board
        </Link>
        {error ? <p className="rounded border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p> : null}
        {prompt ? <EmailReminderPrompt applicationId={application.id} onDone={() => setPrompt(false)} /> : null}

        {application.reminder_due ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900" role="status">
            <p>Time to follow up on this application.</p>
            <button className="rounded border border-amber-400 bg-white px-3 py-1.5" type="button" onClick={() => patch({ follow_up_at: null })}>
              Dismiss reminder
            </button>
          </div>
        ) : null}

        {editing ? (
          <form className="space-y-3 rounded border border-zinc-200 bg-white p-5" onSubmit={saveEdit}>
            <label className="block text-sm font-medium">Job title<input className={inputClass} name="title" required maxLength={200} defaultValue={application.title} /></label>
            <label className="block text-sm font-medium">Company<input className={inputClass} name="company" required maxLength={200} defaultValue={application.company} /></label>
            <label className="block text-sm font-medium">Link<input className={inputClass} name="link_url" type="url" maxLength={2048} defaultValue={application.link_url ?? ""} /></label>
            <label className="block text-sm font-medium">Location<input className={inputClass} name="location" maxLength={120} defaultValue={application.location ?? ""} /></label>
            <label className="block text-sm font-medium">Salary<input className={inputClass} name="salary_text" maxLength={120} defaultValue={application.salary_text ?? ""} /></label>
            <label className="block text-sm font-medium">Where you found it<input className={inputClass} name="source_label" maxLength={80} defaultValue={application.source_label ?? ""} /></label>
            <label className="block text-sm font-medium">Posting text<textarea className={inputClass} name="posting_text" rows={8} maxLength={20000} defaultValue={application.posting_text ?? ""} /></label>
            <div className="flex gap-2">
              <button className="rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white" type="submit">Save</button>
              <button className="rounded border border-zinc-300 bg-white px-3 py-1.5 text-sm" type="button" onClick={() => setEditing(false)}>Cancel</button>
            </div>
          </form>
        ) : (
          <section className="rounded border border-zinc-200 bg-white p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h1 className="break-words text-2xl font-semibold text-zinc-950">{application.title}</h1>
                <p className="mt-1 break-words text-zinc-700">{application.company}</p>
              </div>
              <button className="rounded border border-zinc-300 bg-white px-3 py-1.5 text-sm" type="button" onClick={() => setEditing(true)}>
                Edit details
              </button>
            </div>
            <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-3">
              <div><dt className="text-zinc-500">Location</dt><dd className="break-words">{application.location ?? "Not set"}</dd></div>
              <div><dt className="text-zinc-500">Salary</dt><dd className="break-words">{application.salary_text ?? "Not set"}</dd></div>
              <div><dt className="text-zinc-500">Found via</dt><dd className="break-words">{application.source_label ?? "Not set"}</dd></div>
            </dl>
            {application.link_url ? (
              <div className="mt-4">
                <p className="mb-1 text-sm text-zinc-500">Link</p>
                <ExternalLink url={application.link_url} />
              </div>
            ) : null}
            {application.posting_text ? (
              <div className="mt-4">
                <h2 className="mb-1 text-sm font-semibold text-zinc-800">Posting text</h2>
                <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded bg-zinc-50 p-3 font-sans text-sm text-zinc-800">{application.posting_text}</pre>
              </div>
            ) : null}
          </section>
        )}

        <FitPanel applicationId={application.id} hasText={Boolean(application.posting_text)} />

        <DraftsPanel applicationId={application.id} />

        <InterviewPrepPanel applicationId={application.id} hasText={Boolean(application.posting_text)} />

        <section className="rounded border border-zinc-200 bg-white p-5">
          <h2 className="text-lg font-semibold text-zinc-950">Timeline</h2>
          <form className="mt-3 flex gap-2" onSubmit={addNote}>
            <label className="flex-1 text-sm">
              <span className="sr-only">Add a note</span>
              <textarea className="w-full rounded border border-zinc-300 px-3 py-2 text-sm" name="note" rows={2} maxLength={2000} placeholder="Add a note" required />
            </label>
            <button className="self-start rounded bg-zinc-950 px-3 py-2 text-sm font-medium text-white" type="submit">Add note</button>
          </form>
          <ol className="mt-4 space-y-3">
            {[...application.events].reverse().map((event) => (
              <li key={event.id} className="border-l-2 border-zinc-200 pl-3 text-sm">
                <p className="text-xs text-zinc-500">{formatDateTime(event.created_at)}</p>
                <p className="font-medium text-zinc-800">{describe(event)}</p>
                {event.body ? <p className="whitespace-pre-wrap break-words text-zinc-700">{event.body}</p> : null}
              </li>
            ))}
            {application.events.length === 0 ? <li className="text-sm text-zinc-500">Nothing yet.</li> : null}
          </ol>
        </section>
      </div>

      <aside className="space-y-5">
        <section className="rounded border border-zinc-200 bg-white p-5 text-sm">
          <label className="block font-medium text-zinc-800">
            Status
            <select
              className={inputClass}
              value={application.status}
              onChange={(event) => patch({ status: event.target.value as ApplicationStatus })}
            >
              {STATUSES.map((status) => (
                <option key={status} value={status}>{STATUS_LABELS[status]}</option>
              ))}
            </select>
          </label>
          {application.applied_on ? <p className="mt-3 text-zinc-600">Applied on {formatDate(application.applied_on)}</p> : null}
        </section>

        <section className="rounded border border-zinc-200 bg-white p-5 text-sm">
          <label className="block font-medium text-zinc-800">
            Interview date and time
            <input
              className={inputClass}
              type="datetime-local"
              value={toLocalInputValue(application.interview_at)}
              onChange={(event) => patch({ interview_at: fromLocalInputValue(event.target.value) })}
            />
          </label>
        </section>

        <section className="rounded border border-zinc-200 bg-white p-5 text-sm">
          <label className="block font-medium text-zinc-800">
            Follow-up reminder
            <input
              className={inputClass}
              type="datetime-local"
              value={toLocalInputValue(application.follow_up_at)}
              onChange={(event) => patch({ follow_up_at: fromLocalInputValue(event.target.value) })}
            />
          </label>
          <button className="mt-2 text-teal-800 underline" type="button" onClick={() => patch({ follow_up_at: null })}>
            Remove reminder
          </button>
        </section>

        <section className="rounded border border-zinc-200 bg-white p-5 text-sm">
          {confirmDelete ? (
            <div>
              <p className="text-zinc-800">Delete this job with its notes? This cannot be undone.</p>
              <div className="mt-3 flex gap-2">
                <button className="rounded bg-red-700 px-3 py-1.5 font-medium text-white" type="button" onClick={remove}>Delete</button>
                <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" type="button" onClick={() => setConfirmDelete(false)}>Keep</button>
              </div>
            </div>
          ) : (
            <button className="text-red-700 underline" type="button" onClick={() => setConfirmDelete(true)}>Delete this job</button>
          )}
        </section>
      </aside>
    </div>
  );
}
