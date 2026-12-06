"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { request } from "@/lib/applications";
import { reviewBadge, singaporeToday, type AdminGuideTopic } from "@/lib/guidance";

/** Admin list of guide topics: overdue badge, mark reviewed, publish and unpublish (FR-032, FR-036). */
export function AdminGuidancePanel() {
  const [topics, setTopics] = useState<AdminGuideTopic[]>([]);
  const [onlyOverdue, setOnlyOverdue] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setTopics(await request<AdminGuideTopic[]>(`/admin/guidance${onlyOverdue ? "?overdue=true" : ""}`));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load guide topics.");
    }
  }, [onlyOverdue]);

  useEffect(() => {
    void load();
  }, [load]);

  async function patch(topic: AdminGuideTopic, body: Record<string, unknown>) {
    setError(null);
    try {
      const updated = await request<AdminGuideTopic>(`/admin/guidance/${topic.id}`, { method: "PATCH", body: JSON.stringify(body) });
      setTopics((current) => current.map((item) => (item.id === updated.id ? updated : item)));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save.");
    }
  }

  return (
    <div className="space-y-5">
      <Link className="text-sm text-teal-800 underline" href="/admin">Back to admin</Link>
      <h1 className="text-2xl font-semibold text-zinc-950">Guide topics</h1>
      <p className="text-sm text-zinc-600">
        A topic can be published only after you have checked it against its official page and marked it reviewed. Reviews are due every 12 months.
      </p>
      <label className="flex items-center gap-2 text-sm text-zinc-800">
        <input type="checkbox" checked={onlyOverdue} onChange={(event) => setOnlyOverdue(event.target.checked)} />
        Show only topics overdue for review
      </label>
      {error ? <p className="rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">{error}</p> : null}
      <ul className="space-y-3">
        {topics.map((topic) => (
          <li key={topic.id} className="rounded border border-zinc-200 bg-white p-4 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium text-zinc-950">{topic.title}</span>
              <span className={`rounded px-2 py-0.5 text-xs font-medium ${topic.overdue ? "bg-red-100 text-red-800" : "bg-zinc-100 text-zinc-700"}`}>{reviewBadge(topic)}</span>
              <span className="rounded bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700">{topic.published ? "Published" : "Unpublished"}</span>
            </div>
            <p className="mt-1 break-all text-xs text-zinc-500">{topic.slug} · {topic.official_url}</p>
            <p className="mt-1 text-xs text-zinc-600">
              Last reviewed: {topic.last_reviewed_on ?? "never"}
              {topic.next_review_due ? ` · next review due ${topic.next_review_due}` : ""}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" type="button" onClick={() => patch(topic, { last_reviewed_on: singaporeToday() })}>Mark reviewed today</button>
              {topic.published ? (
                <button className="rounded border border-zinc-300 bg-white px-3 py-1.5" type="button" onClick={() => patch(topic, { published: false })}>Unpublish</button>
              ) : (
                <button className="rounded bg-zinc-950 px-3 py-1.5 font-medium text-white disabled:bg-zinc-400" disabled={!topic.last_reviewed_on} type="button" onClick={() => patch(topic, { published: true })}>Publish</button>
              )}
            </div>
            {!topic.published && !topic.last_reviewed_on ? <p className="mt-2 text-xs text-zinc-500">Mark it reviewed first; publishing needs a review date.</p> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
