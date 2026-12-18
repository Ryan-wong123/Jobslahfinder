"use client";

import { useEffect, useState } from "react";
import { LineChart } from "@/components/LineChart";
import { apiFetch } from "@/lib/api";
import { PALETTE, quarterValue, type Series } from "@/lib/charts";
import { formatRate, formatRatio, type MartData, type Overview } from "@/lib/insights";

const MARTS = ["reentry_series", "reentry_by_age", "reentry_by_occupation", "vacancy_ratio_series"] as const;
type Mart = (typeof MARTS)[number];
const DISJOINT_AGE_BANDS = ["Below 30", "30 - 39", "40 - 49", "50 - 59", "60 & Over"];

function toSeries(rows: MartData["rows"], key: string, valueColumn: string, label: string, color: string): Series {
  return {
    id: `${key}-${valueColumn}-${label}`,
    label,
    color,
    points: rows
      .filter((r) => (key === "" ? true : r.__group === label))
      .map((r) => ({ x: quarterValue(String(r.quarter)) ?? NaN, y: typeof r[valueColumn] === "number" ? (r[valueColumn] as number) : null }))
      .filter((p) => Number.isFinite(p.x))
  };
}

/**
 * Public labour-market insights from official Singapore statistics, built by the offline data pipeline. Every chart shows its source,
 * period, refresh time and a "method and limits" note, plus the Open Data Licence attribution. All text is rendered as text.
 */
export function InsightsPanel() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [data, setData] = useState<Partial<Record<Mart, MartData | "unavailable">>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiFetch<Overview>("/insights/labour-market")
      .then((value) => active && setOverview(value))
      .catch(() => active && setError("Unable to load the insights right now."));
    for (const mart of MARTS) {
      apiFetch<MartData>(`/insights/labour-market/${mart}`)
        .then((value) => active && setData((current) => ({ ...current, [mart]: value })))
        .catch(() => active && setData((current) => ({ ...current, [mart]: "unavailable" })));
    }
    return () => {
      active = false;
    };
  }, []);

  const attribution = MARTS.map((m) => data[m]).filter((d): d is MartData => typeof d === "object");

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-zinc-950">Singapore job market: what the official numbers show</h1>
        <p className="mt-1 text-sm text-zinc-700">
          Re-entry into employment after retrenchment, and how many vacancies there are for each unemployed person. Built by an
          open pipeline from Ministry of Manpower data. This is general information, not advice about your own situation.
        </p>
      </header>
      {error ? <p className="rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">{error}</p> : null}

      <Card mart="reentry_series" data={data.reentry_series} overview={overview}
        headline={(d) => { const last = d.rows[d.rows.length - 1]; return last ? `Latest (${last.quarter}): ${formatRate(last.rate_6m)} back in work within 6 months, ${formatRate(last.rate_12m)} within 12 months.` : ""; }}
        chart={(d) => <LineChart title="Re-entry rate by quarter of retrenchment" yLabel="% re-employed" formatY={(v) => `${v}%`}
          series={[toSeries(d.rows, "", "rate_6m", "Within 6 months", PALETTE[0]), toSeries(d.rows, "", "rate_12m", "Within 12 months", PALETTE[1])]} />}
        table={(d) => ({ head: ["Quarter", "6 months", "12 months"], body: d.rows.slice(-12).reverse().map((r) => [String(r.quarter), formatRate(r.rate_6m), formatRate(r.rate_12m)]) })} />

      <Card mart="reentry_by_age" data={data.reentry_by_age} overview={overview}
        headline={(d) => { const last = d.rows.filter((r) => r.band_kind === "disjoint" && r.quarter === d.period.to); return last.length ? `Latest (${d.period.to}): ${last.map((r) => `${r.age_band} ${formatRate(r.rate_6m)}`).join(", ")}.` : ""; }}
        chart={(d) => {
          const rows = d.rows.filter((r) => r.band_kind === "disjoint").map((r) => ({ ...r, __group: r.age_band }));
          return <LineChart title="Six-month re-entry rate by age band" yLabel="% re-employed" formatY={(v) => `${v}%`}
            series={DISJOINT_AGE_BANDS.map((band, i) => toSeries(rows, "g", "rate_6m", band, PALETTE[i % PALETTE.length]))} />;
        }}
        table={(d) => ({ head: ["Age band", "Latest quarter", "6-month rate"], body: d.rows.filter((r) => r.quarter === d.period.to).map((r) => [String(r.age_band), String(r.quarter), formatRate(r.rate_6m)]) })} />

      <Card mart="reentry_by_occupation" data={data.reentry_by_occupation} overview={overview}
        headline={(d) => { const last = d.rows.filter((r) => r.quarter === d.period.to); return last.length ? `Latest (${d.period.to}): ${last.map((r) => `${r.occupation_group}: ${formatRate(r.rate_6m)}`).join("; ")}.` : ""; }}
        chart={(d) => {
          const groups = Array.from(new Set(d.rows.map((r) => String(r.occupation_group))));
          const rows = d.rows.map((r) => ({ ...r, __group: r.occupation_group }));
          return <LineChart title="Six-month re-entry rate by occupation group" yLabel="% re-employed" formatY={(v) => `${v}%`}
            series={groups.map((g, i) => toSeries(rows, "g", "rate_6m", g, PALETTE[i % PALETTE.length]))} />;
        }}
        table={(d) => ({ head: ["Occupation group", "Latest quarter", "6-month rate"], body: d.rows.filter((r) => r.quarter === d.period.to).map((r) => [String(r.occupation_group), String(r.quarter), formatRate(r.rate_6m)]) })} />

      <Card mart="vacancy_ratio_series" data={data.vacancy_ratio_series} overview={overview}
        headline={(d) => { const last = d.rows[d.rows.length - 1]; return last ? `Latest (${last.quarter}): ${formatRatio(last.vacancies_per_unemployed)} vacancies for each unemployed person.` : ""; }}
        chart={(d) => <LineChart title="Job vacancies per unemployed person by quarter" yLabel="vacancies per unemployed person" formatY={(v) => v.toFixed(1)}
          series={[toSeries(d.rows, "", "vacancies_per_unemployed", "Vacancies per unemployed person", PALETTE[2])]} />}
        table={(d) => ({ head: ["Quarter", "Vacancies per unemployed person"], body: d.rows.slice(-12).reverse().map((r) => [String(r.quarter), formatRatio(r.vacancies_per_unemployed)]) })} />

      <footer className="rounded border border-zinc-200 bg-zinc-50 p-4 text-xs text-zinc-700">
        <p>Data come from the Ministry of Manpower through data.gov.sg and are refreshed by an automated, checked pipeline; a file that fails its checks is not published.</p>
        <ul className="mt-2 space-y-1">{attribution.map((d) => <li key={d.mart}>{d.attribution}</li>)}</ul>
      </footer>
    </div>
  );
}

type CardProps = {
  mart: Mart;
  data: MartData | "unavailable" | undefined;
  overview: Overview | null;
  headline: (d: MartData) => string;
  chart: (d: MartData) => React.ReactNode;
  table: (d: MartData) => { head: string[]; body: string[][] };
};

function Card({ mart, data, overview, headline, chart, table }: CardProps) {
  const info = overview?.marts.find((m) => m.mart === mart);
  if (data === undefined) return <section className="rounded border border-zinc-200 bg-white p-5"><p className="text-sm text-zinc-600">Loading...</p></section>;
  if (data === "unavailable") {
    return (
      <section className="rounded border border-zinc-200 bg-white p-5">
        <h2 className="text-lg font-semibold text-zinc-950">{info?.title ?? mart}</h2>
        <p className="mt-2 text-sm text-zinc-700">This data is not available yet.</p>
      </section>
    );
  }
  const { head, body } = table(data);
  return (
    <section className="rounded border border-zinc-200 bg-white p-5" aria-label={data.title}>
      <h2 className="text-lg font-semibold text-zinc-950">{data.title}</h2>
      <p className="mt-1 text-sm text-zinc-700">{data.description}</p>
      <p className="mt-3 text-sm font-medium text-zinc-900">{headline(data)}</p>
      <div className="mt-3">{chart(data)}</div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-medium text-zinc-900">Show the numbers</summary>
        <table className="mt-2 w-full text-left text-xs">
          <thead><tr>{head.map((h) => <th key={h} className="border-b border-zinc-200 py-1 pr-3 font-medium">{h}</th>)}</tr></thead>
          <tbody>{body.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j} className="border-b border-zinc-100 py-1 pr-3">{cell}</td>)}</tr>)}</tbody>
        </table>
      </details>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer font-medium text-zinc-900">Method and limits</summary>
        <p className="mt-2 text-xs text-zinc-700">{data.method_note}</p>
      </details>
      <p className="mt-3 text-xs text-zinc-600">
        Source: {data.source}. Period: {data.period.from} to {data.period.to}. Refreshed: {data.refreshed_at}.
      </p>
    </section>
  );
}
