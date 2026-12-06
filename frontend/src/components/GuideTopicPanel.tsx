"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ExternalLink } from "@/components/ExternalLink";
import { request } from "@/lib/applications";
import { GUIDE_NOTICE, type GuideTopic } from "@/lib/guidance";

/** One guide topic: an original summary, the notice, the review date and the official link (click-through warning). */
export function GuideTopicPanel({ slug }: { slug: string }) {
  const [topic, setTopic] = useState<GuideTopic | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    request<GuideTopic>(`/guidance/${encodeURIComponent(slug)}`)
      .then(setTopic)
      .catch(() => setError("This topic is not available."));
  }, [slug]);

  return (
    <div className="space-y-4">
      <Link className="text-sm text-teal-800 underline" href="/guide">Back to the guide</Link>
      {error ? <p className="text-sm text-amber-900" role="alert">{error}</p> : null}
      {topic ? (
        <article className="rounded border border-zinc-200 bg-white p-5">
          <h1 className="text-2xl font-semibold text-zinc-950">{topic.title}</h1>
          <p className="mt-1 text-xs text-zinc-500">Last reviewed {topic.last_reviewed_on}</p>
          <p className="mt-3 rounded bg-amber-50 p-3 text-sm text-amber-900">{GUIDE_NOTICE}</p>
          <p className="mt-4 whitespace-pre-wrap break-words text-sm leading-6 text-zinc-800">{topic.summary}</p>
          <h2 className="mt-5 text-sm font-semibold text-zinc-900">Official source</h2>
          <ExternalLink url={topic.official_url} />
        </article>
      ) : null}
    </div>
  );
}
