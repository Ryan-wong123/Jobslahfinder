"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { request } from "@/lib/applications";
import { GUIDE_NOTICE, type GuideTopic } from "@/lib/guidance";

/** Published guide topics, with links on to the roadmaps and salary trends that were already available. */
export function GuideList() {
  const [topics, setTopics] = useState<GuideTopic[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    request<GuideTopic[]>("/guidance")
      .then(setTopics)
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to load the guide."));
  }, []);

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold text-zinc-950">Singapore job-search guide</h1>
      <p className="text-sm text-zinc-600">{GUIDE_NOTICE}</p>
      {error ? <p className="rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">{error}</p> : null}
      {topics && topics.length === 0 ? <p className="text-sm text-zinc-600">No guide topics are published yet.</p> : null}
      <ul className="space-y-3">
        {(topics ?? []).map((topic) => (
          <li key={topic.slug} className="rounded border border-zinc-200 bg-white p-4">
            <Link className="font-medium text-teal-800 underline" href={`/guide/${topic.slug}`}>{topic.title}</Link>
            <p className="mt-1 text-xs text-zinc-500">Last reviewed {topic.last_reviewed_on}</p>
          </li>
        ))}
      </ul>
      <p className="text-sm text-zinc-700">
        Also see the <Link className="text-teal-800 underline" href="/roadmaps">career roadmaps</Link> and{" "}
        <Link className="text-teal-800 underline" href="/salary-trends">salary trends</Link>.
      </p>
    </div>
  );
}
