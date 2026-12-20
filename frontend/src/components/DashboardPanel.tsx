"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { FeatureGroups } from "@/components/FeatureGroups";
import { apiFetch, type User } from "@/lib/api";
import { DISCLAIMER } from "@/lib/features";

/** Signed-in home page for the tools: everything the product offers, grouped by what you are trying to do. */
export function DashboardPanel() {
  const [user, setUser] = useState<User | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    apiFetch<User>("/me")
      .then((current) => {
        if (active) setUser(current);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, []);

  if (failed) {
    return (
      <section className="mx-auto max-w-3xl px-6 py-12">
        <h1 className="text-2xl font-semibold text-zinc-950">Please sign in</h1>
        <p className="mt-2 text-sm text-zinc-700">Your dashboard is private to your account.</p>
        <Link className="mt-4 inline-block rounded bg-zinc-950 px-4 py-2 text-sm font-medium text-white" href="/login">
          Sign in
        </Link>
      </section>
    );
  }

  return (
    <section className="mx-auto max-w-6xl px-6 py-8">
      <header className="mb-8">
        <h1 className="text-3xl font-semibold text-zinc-950">Your dashboard</h1>
        <p className="mt-2 text-sm text-zinc-600">
          {user ? `Signed in as ${user.email}. ` : ""}
          Everything the companion offers, grouped by what you are trying to do. Start with the first group if you have just lost a job.
        </p>
      </header>
      <FeatureGroups signedIn />
      <p className="mt-10 border-t border-zinc-200 pt-6 text-sm text-zinc-600">{DISCLAIMER}</p>
    </section>
  );
}
