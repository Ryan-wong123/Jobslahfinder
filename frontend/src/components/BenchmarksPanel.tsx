"use client";

import { useState } from "react";
import { ExternalLink } from "@/components/ExternalLink";
import { request } from "@/lib/applications";
import {
  POSITION_LABELS,
  changeText,
  dollarsToCents,
  formatMoney,
  monthsText,
  type Benchmark,
  type Cpf,
  type OfferResult,
  type RunwayResult
} from "@/lib/benchmarks";
import { RESIDENCY, RESIDENCY_LABELS, type Residency } from "@/lib/support";

function CpfBlock({ title, cpf }: { title: string; cpf: Cpf }) {
  if (!cpf.available) return <p className="text-sm text-slate-600">{title}: {cpf.message}</p>;
  return (
    <div className="text-sm text-slate-700">
      <p className="font-semibold">{title}</p>
      <ul className="mt-1 list-disc pl-5">
        <li>Your CPF contribution: {formatMoney(cpf.employee_cents)}{cpf.ceiling_applied ? " (capped at the CPF wage ceiling)" : ""}</li>
        <li>Employer CPF contribution: {formatMoney(cpf.employer_cents)}</li>
        <li>Take-home before income tax: {formatMoney(cpf.take_home_before_tax_cents)}</li>
      </ul>
      <p className="mt-1 text-xs text-slate-500">Assumes: {cpf.assumptions.join("; ")}.</p>
      {cpf.rules.map((rule) => (
        <div key={rule.rule_key} className="text-xs text-slate-500">
          <p>Source, checked {rule.verified_on}:</p>
          <ExternalLink url={rule.source_url} />
        </div>
      ))}
    </div>
  );
}

function BenchmarkBlock({ data }: { data: Benchmark }) {
  return (
    <div className="mt-3 rounded-md border border-slate-200 p-3 text-sm text-slate-700">
      <p className="font-semibold">{POSITION_LABELS[data.position]}</p>
      <p>{data.explanation}</p>
      <p className="mt-1">
        {data.occupation}, {data.dataset_year}: 25th percentile {formatMoney(data.p25_cents)}, median {formatMoney(data.median_cents)}, 75th percentile {formatMoney(data.p75_cents)}.
        {data.versus_median_pct !== null ? ` Your figure is ${changeText(data.versus_median_pct)} the median.` : ""}
      </p>
      <p className="mt-1 text-xs text-slate-500">Covers {data.coverage_note}. {data.notice}</p>
    </div>
  );
}

/** Salary benchmark, offer comparison and runway. Everything is calculated from the numbers typed here and nothing is saved. */
export function BenchmarksPanel() {
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<string[]>([]);
  const [occupation, setOccupation] = useState("");
  const [offer, setOffer] = useState("");
  const [previous, setPrevious] = useState("");
  const [age, setAge] = useState("");
  const [residency, setResidency] = useState<Residency>("citizen");
  const [offerResult, setOfferResult] = useState<OfferResult | null>(null);
  const [savings, setSavings] = useState("");
  const [expenses, setExpenses] = useState("");
  const [support, setSupport] = useState("");
  const [cpfBalance, setCpfBalance] = useState("");
  const [runwayResult, setRunwayResult] = useState<RunwayResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function search() {
    setError(null);
    if (query.trim().length < 2) return setError("Type at least two letters of the occupation.");
    try {
      const data = await request<{ items: string[] }>(`/benchmarks/occupations?q=${encodeURIComponent(query.trim())}`);
      setMatches(data.items);
      if (data.items.length === 0) setError("No official occupation matches that. Try a shorter word.");
    } catch {
      setError("Occupation search is not available right now.");
    }
  }

  async function compare() {
    setError(null);
    setOfferResult(null);
    const offerCents = dollarsToCents(offer);
    const prevCents = previous.trim() ? dollarsToCents(previous) : null;
    const ageNumber = Number(age);
    if (offerCents === null || (previous.trim() && prevCents === null)) return setError("Enter the monthly amounts in dollars, for example 5200.");
    if (!Number.isInteger(ageNumber) || ageNumber < 15 || ageNumber > 100) return setError("Enter your age between 15 and 100.");
    try {
      setOfferResult(
        await request<OfferResult>("/benchmarks/offer", {
          method: "POST",
          body: JSON.stringify({
            offer_gross_monthly_cents: offerCents,
            previous_gross_monthly_cents: prevCents,
            age: ageNumber,
            residency,
            occupation: occupation || null
          })
        })
      );
    } catch {
      setError("The comparison could not be completed. Check the amounts and try again.");
    }
  }

  async function calculateRunway() {
    setError(null);
    setRunwayResult(null);
    const s = dollarsToCents(savings);
    const e = dollarsToCents(expenses);
    const h = support.trim() ? dollarsToCents(support) : 0;
    const c = cpfBalance.trim() ? dollarsToCents(cpfBalance) : null;
    if (s === null || e === null || h === null || (cpfBalance.trim() && c === null)) return setError("Enter amounts in dollars, for example 12000.");
    try {
      setRunwayResult(
        await request<RunwayResult>("/benchmarks/runway", {
          method: "POST",
          body: JSON.stringify({ liquid_savings_cents: s, monthly_expenses_cents: e, expected_monthly_support_cents: h, include_cpf_cents: c })
        })
      );
    } catch {
      setError("The calculation could not be completed. Check the amounts and try again.");
    }
  }

  const field = "mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm";
  return (
    <div className="space-y-8">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">Offer and salary check</h1>
        <p className="mt-1 text-sm text-slate-600">
          Compare a figure with official Ministry of Manpower wages, estimate the CPF taken from it, and see how long your savings last. Nothing you type here is saved.
          These are estimates, not advice.
        </p>
      </header>
      {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}

      <section aria-labelledby="occ" className="space-y-2">
        <h2 id="occ" className="text-lg font-semibold">1. Find your occupation</h2>
        <div className="flex gap-2">
          <input aria-label="Occupation" className={field} value={query} maxLength={60} onChange={(e) => setQuery(e.target.value)} placeholder="for example accountant" />
          <button type="button" onClick={search} className="rounded-md bg-slate-900 px-4 py-2 text-sm text-white">Search</button>
        </div>
        {matches.length > 0 && (
          <ul className="flex flex-wrap gap-2">
            {matches.map((name) => (
              <li key={name}>
                <button type="button" aria-pressed={name === occupation} onClick={() => setOccupation(name)}
                  className={`rounded-full border px-3 py-1 text-sm ${name === occupation ? "border-slate-900 bg-slate-900 text-white" : "border-slate-300"}`}>{name}</button>
              </li>
            ))}
          </ul>
        )}
        {occupation && <p className="text-sm text-slate-700">Selected: {occupation}</p>}
      </section>

      <section aria-labelledby="offer" className="space-y-2">
        <h2 id="offer" className="text-lg font-semibold">2. Compare an offer</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm">Offered gross monthly salary (S$)<input className={field} inputMode="decimal" value={offer} onChange={(e) => setOffer(e.target.value)} /></label>
          <label className="text-sm">Previous gross monthly salary (optional, S$)<input className={field} inputMode="decimal" value={previous} onChange={(e) => setPrevious(e.target.value)} /></label>
          <label className="text-sm">Your age<input className={field} inputMode="numeric" value={age} onChange={(e) => setAge(e.target.value)} /></label>
          <label className="text-sm">Residency
            <select className={field} value={residency} onChange={(e) => setResidency(e.target.value as Residency)}>
              {RESIDENCY.map((r) => <option key={r} value={r}>{RESIDENCY_LABELS[r]}</option>)}
            </select>
          </label>
        </div>
        <button type="button" onClick={compare} className="rounded-md bg-slate-900 px-4 py-2 text-sm text-white">Compare</button>
        {offerResult && (
          <div className="space-y-3">
            {offerResult.change_pct !== null && offerResult.change_cents !== null && (
              <p className="text-sm text-slate-800">The offer is {changeText(offerResult.change_pct)} your previous salary ({formatMoney(offerResult.change_cents)} a month).</p>
            )}
            {offerResult.benchmark && <BenchmarkBlock data={offerResult.benchmark} />}
            <CpfBlock title="Offer" cpf={offerResult.cpf} />
            {offerResult.previous_cpf && <CpfBlock title="Previous salary" cpf={offerResult.previous_cpf} />}
            {offerResult.take_home_change_cents !== null && (
              <p className="text-sm text-slate-800">Estimated change in take-home before tax: {formatMoney(offerResult.take_home_change_cents)} a month.</p>
            )}
          </div>
        )}
      </section>

      <section aria-labelledby="runway" className="space-y-2">
        <h2 id="runway" className="text-lg font-semibold">3. How long will my savings last?</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm">Savings you can use now (S$)<input className={field} inputMode="decimal" value={savings} onChange={(e) => setSavings(e.target.value)} /></label>
          <label className="text-sm">Monthly spending (S$)<input className={field} inputMode="decimal" value={expenses} onChange={(e) => setExpenses(e.target.value)} /></label>
          <label className="text-sm">Expected monthly support (optional, S$)<input className={field} inputMode="decimal" value={support} onChange={(e) => setSupport(e.target.value)} /></label>
          <label className="text-sm">CPF balance to also count (optional, S$)<input className={field} inputMode="decimal" value={cpfBalance} onChange={(e) => setCpfBalance(e.target.value)} /></label>
        </div>
        <button type="button" onClick={calculateRunway} className="rounded-md bg-slate-900 px-4 py-2 text-sm text-white">Calculate</button>
        {runwayResult && (
          <div className="text-sm text-slate-800">
            {runwayResult.no_drawdown ? <p>{runwayResult.message}</p> : <p>Your savings last about {monthsText(runwayResult.months)} at {formatMoney(runwayResult.net_monthly_spend_cents)} a month.{runwayResult.months_including_cpf !== null ? ` Counting your CPF balance too: about ${monthsText(runwayResult.months_including_cpf)}.` : ""}</p>}
            <ul className="mt-1 list-disc pl-5 text-xs text-slate-500">{runwayResult.assumptions.map((a) => <li key={a}>{a}</li>)}</ul>
          </div>
        )}
      </section>
    </div>
  );
}
