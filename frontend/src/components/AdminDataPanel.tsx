"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { request } from "@/lib/applications";
import { suppressedText, type ProductMetrics, type Suppressed } from "@/lib/personalInsights";

type Quality = {
  available: boolean;
  latest_run: { id: number; started_at: string | null; finished_at: string | null; outcome: string } | null;
  checks: { total: number; failed: number };
  failed_checks: { check: string; severity: string; observed: string | number | null }[];
  quarantined_batches: number;
  sources: { source: string; dataset_id: string | null; licence: string | null; cadence_days: number; last_promoted_at: string | null; rows: number | null; age_days: number | null; stale: boolean }[];
  stale_sources: string[];
};
type Runs = { available: boolean; items: { id: number; started_at: string | null; finished_at: string | null; outcome: string; git_sha: string | null; rows: Record<string, number> }[]; total: number };

function Counts({ title, cells }: { title: string; cells: Record<string, Suppressed> }) {
  return (
    <div>
      <h3 className="font-semibold">{title}</h3>
      <table className="mt-1 text-sm"><tbody>
        {Object.entries(cells).map(([key, cell]) => (
          <tr key={key} className="border-b border-zinc-200"><th scope="row" className="py-1 pr-6 text-left font-normal">{key.replaceAll("_", " ").toLowerCase()}</th><td className="py-1 text-right">{suppressedText(cell)}</td></tr>
        ))}
      </tbody></table>
    </div>
  );
}

/** Administrator view of the data pipeline and aggregate product counts. No user content is shown or available to this page. */
export function AdminDataPanel() {
  const [quality, setQuality] = useState<Quality | null>(null);
  const [runs, setRuns] = useState<Runs | null>(null);
  const [metrics, setMetrics] = useState<ProductMetrics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [q, r, m] = await Promise.all([request<Quality>("/admin/data/quality"), request<Runs>("/admin/data/runs?page_size=10"), request<ProductMetrics>("/admin/data/product-metrics")]);
        setQuality(q);
        setRuns(r);
        setMetrics(m);
      } catch {
        setError("These views could not be loaded. Administrator access with two-factor sign-in is required.");
      }
    })();
  }, []);

  if (error) return <p role="alert" className="text-sm text-red-800">{error}</p>;
  if (!quality || !runs || !metrics) return <p className="text-sm text-zinc-600">Loading...</p>;
  return (
    <div className="space-y-8">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Data platform and product counts</h1>
        <Link className="text-sm underline" href="/admin">Back to admin</Link>
      </header>

      <section aria-labelledby="quality">
        <h2 id="quality" className="text-lg font-semibold">Data quality</h2>
        {!quality.available ? <p className="text-sm text-zinc-600">The pipeline has not run yet.</p> : (
          <>
            <p className="text-sm">Latest run: {quality.latest_run ? `#${quality.latest_run.id}, ${quality.latest_run.outcome}, started ${quality.latest_run.started_at ?? "unknown"}` : "none"}. Checks: {quality.checks.total - quality.checks.failed} of {quality.checks.total} passed. Quarantined batches: {quality.quarantined_batches}.</p>
            {quality.stale_sources.length > 0 && <p role="alert" className="mt-2 rounded-md bg-amber-50 p-2 text-sm text-amber-900">Stale sources: {quality.stale_sources.join(", ")}</p>}
            {quality.failed_checks.length > 0 && <ul className="mt-2 list-disc pl-5 text-sm text-red-800">{quality.failed_checks.map((c) => <li key={c.check}>{c.check} ({c.severity}): {String(c.observed)}</li>)}</ul>}
            <table className="mt-3 w-full text-sm"><thead><tr className="text-left"><th>Source</th><th>Last loaded</th><th>Rows</th><th>Age (days)</th><th>Status</th></tr></thead><tbody>
              {quality.sources.map((s) => <tr key={s.source} className="border-t border-zinc-200"><td>{s.source}</td><td>{s.last_promoted_at ?? "never"}</td><td>{s.rows ?? "-"}</td><td>{s.age_days ?? "-"}</td><td>{s.stale ? "stale" : "fresh"}</td></tr>)}
            </tbody></table>
          </>
        )}
      </section>

      <section aria-labelledby="runs">
        <h2 id="runs" className="text-lg font-semibold">Recent pipeline runs ({runs.total} in total)</h2>
        <ul className="mt-1 space-y-1 text-sm">{runs.items.map((r) => <li key={r.id}>#{r.id} {r.outcome} {r.started_at ?? ""} {r.git_sha ? `(${r.git_sha.slice(0, 7)})` : ""}</li>)}</ul>
      </section>

      <section aria-labelledby="metrics" className="space-y-3">
        <h2 id="metrics" className="text-lg font-semibold">Product counts</h2>
        <p className="text-sm text-zinc-600">{metrics.note}</p>
        <div className="grid gap-6 sm:grid-cols-2">
          <Counts title="Accounts by role" cells={metrics.users_by_role} />
          <Counts title="Applications by status" cells={metrics.applications_by_status} />
          <Counts title="Email suggestions by state" cells={metrics.email_suggestions_by_state} />
          <Counts title="Other totals" cells={metrics.totals} />
        </div>
      </section>
    </div>
  );
}
