"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { FeatureGroups } from "@/components/FeatureGroups";
import { apiFetch, type User } from "@/lib/api";
import { DATA_SOURCES, DISCLAIMER, PROMISES } from "@/lib/features";

type Headline = { quarter: string; rate_6m: number | null; rate_12m: number | null };

/** "2026-Q2" to "2026 Q2". */
function quarterText(quarter: string): string {
  return quarter.replace("-", " ");
}

/**
 * The public landing page: what the product is for, everything it offers, how it treats data and where the numbers come from.
 * Signed-in people are sent on (job seekers to the tracker board, administrators to the admin dashboard).
 */
export function HomeHub() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [headline, setHeadline] = useState<Headline | null>(null);

  useEffect(() => {
    let active = true;
    apiFetch<User>("/me")
      .then((currentUser) => {
        if (active) {
          setUser(currentUser);
          // The tracker board is the signed-in home for job seekers (T026); administrators start on the admin dashboard.
          router.replace(currentUser.role === "ADMIN" ? "/admin" : "/board");
        }
      })
      .catch(() => {
        if (active) {
          setUser(null);
        }
      })
      .finally(() => {
        if (active) {
          setLoaded(true);
        }
      });
    // The latest official re-entry figure, when the data platform has loaded it. Failure just hides the sentence.
    apiFetch<{ rows: Headline[] }>("/insights/labour-market/reentry_series?limit=1")
      .then((data) => {
        const row = data.rows?.[data.rows.length - 1];
        if (active && row && row.rate_6m !== null) setHeadline(row);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [router]);

  return (
    <section className="mx-auto flex min-h-screen max-w-6xl flex-col px-6 py-8">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-200 pb-5">
        <Link href="/" className="text-sm font-semibold text-zinc-950">
          Singapore Re-entry Companion
        </Link>
        <nav aria-label="Site" className="flex items-center gap-2 text-sm">
          <Link className="rounded px-3 py-2 text-zinc-700 hover:bg-zinc-100" href="/insights">
            Job market data
          </Link>
          <Link className="rounded px-3 py-2 text-zinc-700 hover:bg-zinc-100" href="/privacy">
            Privacy
          </Link>
          {loaded && user ? (
            <Link className="rounded bg-zinc-950 px-3 py-2 font-medium text-white" href="/account">
              Account
            </Link>
          ) : (
            <>
              <Link className="rounded px-3 py-2 text-zinc-700 hover:bg-zinc-100" href="/login">
                Sign in
              </Link>
              <Link className="rounded bg-zinc-950 px-3 py-2 font-medium text-white" href="/register">
                Create account
              </Link>
            </>
          )}
        </nav>
      </header>

      <div className="py-12">
        <p className="text-sm font-medium uppercase tracking-wide text-teal-700">For people in Singapore losing or changing jobs</p>
        <h1 className="mt-3 max-w-3xl text-4xl font-semibold leading-tight text-zinc-950">
          Know your rights, claim the support you qualify for, and keep track of every application.
        </h1>
        <p className="mt-4 max-w-3xl text-base leading-7 text-zinc-700">
          Losing a job means working out what you are owed, which schemes can help, what the market looks like, and which of your applications are still alive,
          across many agency pages and a lot of silence from employers. This puts it in one place, using official Singapore sources.
        </p>
        {headline && (
          <p className="mt-4 max-w-3xl rounded border border-teal-200 bg-teal-50 p-3 text-sm text-teal-900">
            Latest official figure ({quarterText(headline.quarter)}): <strong>{headline.rate_6m}%</strong> of retrenched residents were back in work within six months
            {headline.rate_12m !== null ? ` and ${headline.rate_12m}% within twelve` : ""}. Source: Ministry of Manpower via data.gov.sg.{" "}
            <Link className="underline" href="/insights">
              See the trend
            </Link>
          </p>
        )}
        <div className="mt-6 flex flex-wrap gap-3">
          {user ? (
            <Link className="rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white" href="/dashboard">
              Open your dashboard
            </Link>
          ) : (
            <>
              <Link className="rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white" href="/register">
                Create a free account
              </Link>
              <Link className="rounded border border-zinc-300 bg-white px-4 py-2 text-sm font-medium text-zinc-900" href="/login">
                Sign in
              </Link>
              <Link className="rounded border border-zinc-300 bg-white px-4 py-2 text-sm font-medium text-zinc-900" href="/insights">
                Browse the job market data
              </Link>
            </>
          )}
        </div>
        {!user && <p className="mt-3 text-sm text-zinc-600">The job market data is public. The tools below need an account, so that anything you save stays private to you.</p>}
      </div>

      <div className="pb-12">
        <h2 className="mb-6 text-2xl font-semibold text-zinc-950">What you can do here</h2>
        <FeatureGroups signedIn={Boolean(user)} />
      </div>

      <div className="border-t border-zinc-200 py-12">
        <h2 className="text-2xl font-semibold text-zinc-950">How it treats you and your data</h2>
        <ul className="mt-4 grid gap-4 md:grid-cols-2">
          {PROMISES.map((promise) => (
            <li key={promise.title} className="rounded border border-zinc-200 bg-white p-5">
              <h3 className="text-base font-semibold text-zinc-950">{promise.title}</h3>
              <p className="mt-2 text-sm leading-6 text-zinc-700">{promise.text}</p>
            </li>
          ))}
        </ul>
      </div>

      <div className="border-t border-zinc-200 py-12">
        <h2 className="text-2xl font-semibold text-zinc-950">Where the numbers come from</h2>
        <ul className="mt-4 space-y-3 text-sm leading-6 text-zinc-700">
          {DATA_SOURCES.map((source) => (
            <li key={source.name}>
              <strong className="text-zinc-950">{source.name}.</strong> {source.note}
            </li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-zinc-600">
          The market charts come from an open pipeline that downloads the official files, checks each one against a written data contract and keeps the last good data if a
          file fails.
        </p>
      </div>

      <footer className="mt-auto border-t border-zinc-200 pt-6 text-sm text-zinc-600">
        <p>{DISCLAIMER}</p>
        <p className="mt-2">
          <Link className="underline" href="/privacy">
            Privacy notice
          </Link>
          {" · "}
          <Link className="underline" href="/status">
            Status
          </Link>
        </p>
      </footer>
    </section>
  );
}
