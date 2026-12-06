"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthRequiredError, request } from "@/lib/applications";
import { NEEDS_RESUME, SUGGESTION_LABEL, percent, type Ranking } from "@/lib/fit";

/** Own applications with text, best fit first; applications without text are listed apart. Text nodes only. */
export function RankingPanel() {
  const router = useRouter();
  const [ranking, setRanking] = useState<Ranking | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    request<Ranking>("/applications/ranking")
      .then((result) => active && setRanking(result))
      .catch((caught) => {
        if (caught instanceof AuthRequiredError) {
          router.push("/login");
          return;
        }
        if (active) setError(caught instanceof Error ? caught.message : "Unable to rank your applications.");
      })
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [router]);

  return (
    <div>
      <h1 className="text-2xl font-semibold text-zinc-950">Where to spend effort</h1>
      <p className="mt-1 text-sm text-zinc-600">
        Your applications that have text, ordered by how many of the skills they mention appear on your resume.
      </p>
      <p className="mt-2 inline-block rounded bg-zinc-100 px-2 py-0.5 text-xs font-medium text-zinc-700">{SUGGESTION_LABEL}</p>

      {loading ? <p className="mt-4 text-sm text-zinc-600">Loading...</p> : null}
      {error ? (
        <p className="mt-4 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">
          {error}{" "}
          {error === NEEDS_RESUME ? (
            <Link className="underline" href="/resumes">
              Go to your resume
            </Link>
          ) : null}
        </p>
      ) : null}

      {ranking ? (
        <>
          <ol className="mt-6 space-y-2">
            {ranking.ranked.map((row) => (
              <li key={row.application.id} className="flex flex-wrap items-center justify-between gap-3 rounded border border-zinc-200 bg-white p-3 text-sm">
                <div>
                  <Link className="font-medium text-zinc-950 hover:underline" href={`/applications/${row.application.id}`}>
                    <span className="break-words">{row.application.title}</span>
                  </Link>
                  <p className="break-words text-zinc-600">{row.application.company}</p>
                </div>
                <p className="text-zinc-800">
                  <strong>{percent(row.match_ratio)}</strong>{" "}
                  <span className="text-zinc-500">
                    ({row.matched_count} matched, {row.missing_count} gaps)
                  </span>
                </p>
              </li>
            ))}
            {ranking.ranked.length === 0 ? <li className="text-sm text-zinc-600">No applications with text yet.</li> : null}
          </ol>
          {ranking.unranked.length > 0 ? (
            <section className="mt-8">
              <h2 className="text-lg font-semibold text-zinc-950">Not ranked (no text)</h2>
              <ul className="mt-2 space-y-1 text-sm">
                {ranking.unranked.map((application) => (
                  <li key={application.id}>
                    <Link className="text-teal-800 underline" href={`/applications/${application.id}`}>
                      <span className="break-words">{application.title}</span>
                    </Link>{" "}
                    <span className="break-words text-zinc-600">at {application.company}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
