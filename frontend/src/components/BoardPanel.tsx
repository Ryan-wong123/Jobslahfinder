"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { formatDate } from "@/lib/api";
import { EmailReminderPrompt } from "@/components/EmailReminderPrompt";
import { EmailSuggestionsPanel } from "@/components/EmailSuggestionsPanel";
import { MigrationNotice } from "@/components/MigrationNotice";
import {
  AuthRequiredError,
  STATUSES,
  STATUS_LABELS,
  request,
  type ApplicationDetail,
  type ApplicationPage,
  type ApplicationStatus,
  type ApplicationSummary,
  type Board
} from "@/lib/applications";

type Columns = Record<ApplicationStatus, ApplicationSummary[]>;

function emptyColumns(): Columns {
  return Object.fromEntries(STATUSES.map((status) => [status, []])) as unknown as Columns;
}

/** Six-column tracker board. All job text is rendered as React text nodes, never as HTML. */
export function BoardPanel() {
  const router = useRouter();
  const [columns, setColumns] = useState<Columns>(emptyColumns());
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [search, setSearch] = useState("");
  const [company, setCompany] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [promptFor, setPromptFor] = useState<number | null>(null);
  const filtering = search.trim() !== "" || company.trim() !== "";

  const load = useCallback(async () => {
    try {
      if (filtering) {
        const params = new URLSearchParams({ page_size: "100" });
        if (search.trim()) params.set("q", search.trim());
        if (company.trim()) params.set("company", company.trim());
        const result = await request<ApplicationPage>(`/applications?${params.toString()}`);
        const grouped = emptyColumns();
        for (const item of result.items) grouped[item.status].push(item);
        setColumns(grouped);
        setCounts(Object.fromEntries(STATUSES.map((status) => [status, grouped[status].length])));
      } else {
        const board = await request<Board>("/applications/board");
        setColumns(board.columns);
        setCounts(board.counts);
      }
      setError(null);
    } catch (caught) {
      if (caught instanceof AuthRequiredError) {
        router.push("/login");
        return;
      }
      setError(caught instanceof Error ? caught.message : "Unable to load your board.");
    } finally {
      setLoading(false);
    }
  }, [filtering, search, company, router]);

  useEffect(() => {
    const timer = setTimeout(load, filtering ? 300 : 0);
    return () => clearTimeout(timer);
  }, [load, filtering]);

  async function move(application: ApplicationSummary, status: ApplicationStatus) {
    setError(null);
    try {
      const updated = await request<ApplicationDetail>(`/applications/${application.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status })
      });
      if (updated.email_opt_in_prompt) setPromptFor(application.id);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to move this job.");
    }
  }

  return (
    <div>
      <MigrationNotice />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-zinc-950">Your applications</h1>
          <p className="mt-1 text-sm text-zinc-600">Only you can see these. Add jobs you found anywhere.</p>
        </div>
        <Link className="rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white" href="/applications/new">
          Add a job
        </Link>
      </div>

      <div className="mb-6 flex flex-wrap gap-3">
        <label className="text-sm">
          <span className="sr-only">Search title, company or notes</span>
          <input
            className="w-64 rounded border border-zinc-300 bg-white px-3 py-2 text-sm"
            maxLength={100}
            placeholder="Search title, company, notes"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <label className="text-sm">
          <span className="sr-only">Filter by company</span>
          <input
            className="w-48 rounded border border-zinc-300 bg-white px-3 py-2 text-sm"
            maxLength={200}
            placeholder="Company"
            value={company}
            onChange={(event) => setCompany(event.target.value)}
          />
        </label>
      </div>

      <EmailSuggestionsPanel onApplied={() => void load()} />

      {promptFor !== null ? (
        <div className="mb-6">
          <EmailReminderPrompt applicationId={promptFor} onDone={() => setPromptFor(null)} />
        </div>
      ) : null}
      {error ? <p className="mb-4 rounded border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p> : null}
      {loading ? <p className="text-sm text-zinc-600">Loading your board...</p> : null}

      <div className="grid gap-4 md:grid-cols-3 xl:grid-cols-6">
        {STATUSES.map((status) => (
          <section key={status} aria-label={STATUS_LABELS[status]} className="rounded border border-zinc-200 bg-zinc-100 p-3">
            <h2 className="mb-3 text-sm font-semibold text-zinc-800">
              {STATUS_LABELS[status]} <span className="font-normal text-zinc-500">({counts[status] ?? 0})</span>
            </h2>
            <ul className="space-y-3">
              {columns[status].map((application) => (
                <li key={application.id} className="rounded border border-zinc-200 bg-white p-3 text-sm shadow-sm">
                  <Link className="font-medium text-zinc-950 hover:underline" href={`/applications/${application.id}`}>
                    <span className="break-words">{application.title}</span>
                  </Link>
                  <p className="break-words text-zinc-600">{application.company}</p>
                  {application.no_reply ? (
                    <p className="mt-1 rounded bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700" title="No reply yet is not a rejection">No reply yet</p>
                  ) : null}
                  {application.reminder_due ? (
                    <p className="mt-1 rounded bg-amber-100 px-2 py-0.5 text-xs text-amber-900">Follow up now</p>
                  ) : application.follow_up_at ? (
                    <p className="mt-1 text-xs text-zinc-500">Follow up {formatDate(application.follow_up_at)}</p>
                  ) : null}
                  <label className="mt-2 block text-xs text-zinc-600">
                    Move to
                    <select
                      className="mt-1 w-full rounded border border-zinc-300 bg-white px-2 py-1 text-sm"
                      value={application.status}
                      onChange={(event) => move(application, event.target.value as ApplicationStatus)}
                    >
                      {STATUSES.map((option) => (
                        <option key={option} value={option}>
                          {STATUS_LABELS[option]}
                        </option>
                      ))}
                    </select>
                  </label>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
