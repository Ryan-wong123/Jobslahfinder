"use client";

import { useCallback, useEffect, useState } from "react";
import { ExternalLink } from "@/components/ExternalLink";
import { request } from "@/lib/applications";
import {
  CLAUSES,
  CLAUSE_LABELS,
  COMPARISON_LABELS,
  MAX_SAVED,
  SIZES,
  SIZE_LABELS,
  dollarsToCents,
  formatCents,
  reasonText,
  serviceMonths,
  type Clause,
  type RightsPayload,
  type RightsResult,
  type SavedCheck,
  type Size
} from "@/lib/rights";

/**
 * Retrenchment Rights Check. Every figure comes from the server, which reads verified rule records; this component only
 * collects inputs and shows text. All server strings are rendered as plain text. Nothing is stored unless the user saves.
 */
export function RightsPanel() {
  const [years, setYears] = useState("");
  const [months, setMonths] = useState("");
  const [salary, setSalary] = useState("");
  const [preCut, setPreCut] = useState("");
  const [offer, setOffer] = useState("");
  const [clause, setClause] = useState<Clause>("NONE");
  const [contractAmount, setContractAmount] = useState("");
  const [size, setSize] = useState<Size>("GTE10");
  const [lastDay, setLastDay] = useState("");
  const [remind, setRemind] = useState(false);
  const [result, setResult] = useState<RightsResult | null>(null);
  const [saved, setSaved] = useState<SavedCheck[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const loadSaved = useCallback(async () => {
    try {
      const list = await request<{ items: SavedCheck[] }>("/rights-check/saved");
      setSaved(list.items);
    } catch {
      /* the check itself works without the saved list */
    }
  }, []);

  useEffect(() => {
    void loadSaved();
  }, [loadSaved]);

  function buildPayload(): RightsPayload | null {
    const serviceTotal = serviceMonths(years, months);
    const salaryCents = dollarsToCents(salary);
    if (serviceTotal === null) return fail("Enter your years and months of service (months from 0 to 11, up to 60 years).");
    if (salaryCents === null || salaryCents > 10_000_000) return fail("Enter your monthly salary in dollars, for example 5,000.");
    const preCutCents = preCut.trim() === "" ? null : dollarsToCents(preCut);
    if (preCut.trim() !== "" && preCutCents === null) return fail("Enter the salary before the cut in dollars, or leave it empty.");
    const offerCents = offer.trim() === "" ? null : dollarsToCents(offer);
    if (offer.trim() !== "" && offerCents === null) return fail("Enter the benefit you were offered in dollars, or leave it empty.");
    const contractCents = clause === "AMOUNT" ? dollarsToCents(contractAmount) : null;
    if (clause === "AMOUNT" && contractCents === null) return fail("Enter the amount stated in your contract.");
    if (!/^\d{4}-\d{2}-\d{2}$/.test(lastDay)) return fail("Choose your last day of employment.");
    setError(null);
    return {
      years_of_service_months: serviceTotal,
      monthly_salary_cents: salaryCents,
      pre_cut_monthly_salary_cents: preCutCents,
      offered_benefit_cents: offerCents,
      contract_benefit_clause: clause,
      contract_benefit_cents: contractCents,
      company_size_band: size,
      last_day_of_employment: lastDay
    };
  }

  function fail(message: string): null {
    setError(message);
    return null;
  }

  async function evaluate() {
    const payload = buildPayload();
    if (!payload) return;
    setPending(true);
    try {
      setResult(await request<RightsResult>("/rights-check/evaluate", { method: "POST", body: JSON.stringify(payload) }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to run the check.");
    } finally {
      setPending(false);
    }
  }

  async function save() {
    const payload = buildPayload();
    if (!payload) return;
    setPending(true);
    try {
      await request<SavedCheck>("/rights-check/saved", { method: "POST", body: JSON.stringify({ ...payload, remind_enabled: remind }) });
      await loadSaved();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save.");
    } finally {
      setPending(false);
    }
  }

  async function remove(id: number) {
    setError(null);
    try {
      await request(`/rights-check/saved/${id}`, { method: "DELETE" });
      setSaved((current) => current.filter((item) => item.id !== id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to delete.");
    }
  }

  const input = "mt-1 w-full rounded border border-zinc-300 px-3 py-1.5 text-sm";
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-zinc-950">Retrenchment rights check</h1>
        <p className="mt-1 text-sm text-zinc-700">
          For people in Singapore who have been, or may be, retrenched. See what MOM says about the retrenchment benefit,
          what your employer should do, and the deadline for a TADM claim. This is general information, not legal advice.
        </p>
      </header>
      {error ? <p className="rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">{error}</p> : null}

      <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Your details">
        <h2 className="text-lg font-semibold text-zinc-950">Your details</h2>
        <p className="mt-1 text-xs text-zinc-600">Nothing is saved unless you choose to save the check below.</p>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <div className="flex gap-3">
            <label className="flex-1 text-sm"><span className="font-medium text-zinc-900">Years of service</span>
              <input className={input} inputMode="numeric" value={years} onChange={(e) => setYears(e.target.value)} /></label>
            <label className="flex-1 text-sm"><span className="font-medium text-zinc-900">Extra months</span>
              <input className={input} inputMode="numeric" value={months} onChange={(e) => setMonths(e.target.value)} /></label>
          </div>
          <label className="text-sm"><span className="font-medium text-zinc-900">Last monthly salary (S$)</span>
            <input className={input} inputMode="decimal" value={salary} onChange={(e) => setSalary(e.target.value)} placeholder="5,000" /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Salary before a recent cut (S$, optional)</span>
            <input className={input} inputMode="decimal" value={preCut} onChange={(e) => setPreCut(e.target.value)} /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Benefit you were offered (S$, optional)</span>
            <input className={input} inputMode="decimal" value={offer} onChange={(e) => setOffer(e.target.value)} /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">What your contract or agreement says</span>
            <select className={input} value={clause} onChange={(e) => setClause(e.target.value as Clause)}>
              {CLAUSES.map((value) => <option key={value} value={value}>{CLAUSE_LABELS[value]}</option>)}
            </select></label>
          {clause === "AMOUNT" ? (
            <label className="text-sm"><span className="font-medium text-zinc-900">Amount in your contract (S$)</span>
              <input className={input} inputMode="decimal" value={contractAmount} onChange={(e) => setContractAmount(e.target.value)} /></label>
          ) : null}
          <label className="text-sm"><span className="font-medium text-zinc-900">Size of your employer</span>
            <select className={input} value={size} onChange={(e) => setSize(e.target.value as Size)}>
              {SIZES.map((value) => <option key={value} value={value}>{SIZE_LABELS[value]}</option>)}
            </select></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Your last day of employment</span>
            <input className={input} type="date" value={lastDay} onChange={(e) => setLastDay(e.target.value)} /></label>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button className="rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-60" type="button" disabled={pending} onClick={() => void evaluate()}>Check</button>
          <label className="flex items-center gap-2 text-sm text-zinc-800">
            <input type="checkbox" checked={remind} onChange={(e) => setRemind(e.target.checked)} />
            Remind me before the TADM deadline if I save this
          </label>
          <button className="rounded border border-zinc-300 bg-white px-3 py-1.5 text-sm disabled:opacity-60" type="button" disabled={pending || saved.length >= MAX_SAVED} onClick={() => void save()}>Save this check</button>
          {saved.length >= MAX_SAVED ? <span className="text-xs text-zinc-600">You can keep up to {MAX_SAVED} saved checks.</span> : null}
        </div>
      </section>

      {result ? <ResultView result={result} /> : null}

      {saved.length > 0 ? (
        <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Saved checks">
          <h2 className="text-lg font-semibold text-zinc-950">Saved checks</h2>
          <ul className="mt-3 space-y-3">
            {saved.map((item) => (
              <li key={item.id} className="rounded border border-zinc-200 p-3 text-sm">
                <p className="text-zinc-900">Last day {item.last_day_of_employment}. TADM deadline {item.tadm_deadline}.</p>
                {item.reminder_due ? <p className="mt-1 text-amber-900" role="status">This deadline is close.</p> : null}
                <p className="mt-1 text-xs text-zinc-600">{item.remind_enabled ? "Reminder on." : "Reminder off."}</p>
                <button className="mt-2 rounded border border-zinc-300 px-2 py-1 text-xs" type="button" onClick={() => void remove(item.id)}>Delete</button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

function ResultView({ result }: { result: RightsResult }) {
  const { benefit, notification, tadm } = result;
  return (
    <div className="space-y-4" aria-label="Result">
      <section className="rounded border border-zinc-200 bg-white p-5">
        <h2 className="text-lg font-semibold text-zinc-950">Retrenchment benefit</h2>
        <p className="mt-2 text-sm text-zinc-800">Based on a monthly salary of {formatCents(benefit.basis_monthly_salary_cents)}.</p>
        {benefit.basis_note ? <p className="mt-1 text-sm text-zinc-800">{benefit.basis_note}</p> : null}
        {benefit.service_threshold.available ? (
          <p className="mt-2 text-sm text-zinc-800">{benefit.service_threshold.explanation}</p>
        ) : (
          <p className="mt-2 text-sm text-amber-900">{reasonText(benefit.service_threshold.reason)}</p>
        )}
        {benefit.norm_range_cents ? (
          <p className="mt-3 text-base font-medium text-zinc-950">
            MOM&apos;s advisory norm: {formatCents(benefit.norm_range_cents.min)} to {formatCents(benefit.norm_range_cents.max)} (an estimate)
          </p>
        ) : null}
        {benefit.reference && benefit.reference.kind !== "advisory_norm" ? (
          <p className="mt-2 text-sm text-zinc-800">{benefit.reference.note} Reference: {formatCents(benefit.reference.min_cents)}.</p>
        ) : null}
        {benefit.reference && benefit.reference.kind === "advisory_norm" ? <p className="mt-1 text-xs text-zinc-600">{benefit.reference.note}</p> : null}
        <p className="mt-3 text-sm font-medium text-zinc-900">{COMPARISON_LABELS[benefit.comparison]}</p>
        <p className="mt-1 text-sm text-zinc-800">{benefit.comparison_text}</p>
        {benefit.governing_terms ? <p className="mt-2 text-xs text-zinc-600">{benefit.governing_terms}</p> : null}
        {benefit.advisory_norm ? <p className="mt-2 text-sm text-amber-900">{reasonText(benefit.advisory_norm.reason)}</p> : null}
      </section>

      <section className="rounded border border-zinc-200 bg-white p-5">
        <h2 className="text-lg font-semibold text-zinc-950">What your employer should do</h2>
        {notification.available ? <p className="mt-2 text-sm text-zinc-800">{notification.text}</p> : <p className="mt-2 text-sm text-amber-900">{reasonText(notification.reason)}</p>}
        {result.other.final_pay ? <p className="mt-2 text-sm text-zinc-800">{result.other.final_pay}</p> : null}
        {result.other.cpf ? <p className="mt-2 text-sm text-zinc-800">{result.other.cpf}</p> : null}
      </section>

      <section className="rounded border border-zinc-200 bg-white p-5">
        <h2 className="text-lg font-semibold text-zinc-950">TADM deadline</h2>
        {tadm.available ? (
          <>
            <p className="mt-2 text-base font-medium text-zinc-950">File by {tadm.deadline} ({tadm.days_left >= 0 ? `${tadm.days_left} days left` : "this date has passed"})</p>
            <p className="mt-2 text-sm text-zinc-800">{tadm.text}</p>
            <p className="mt-2 text-sm text-zinc-800">{tadm.scope_note}</p>
          </>
        ) : (
          <p className="mt-2 text-sm text-amber-900">{reasonText(tadm.reason)}</p>
        )}
      </section>

      <section className="rounded border border-zinc-200 bg-white p-5">
        <h2 className="text-lg font-semibold text-zinc-950">Next steps</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-zinc-800">{result.next_steps.map((step) => <li key={step}>{step}</li>)}</ul>
        <ul className="mt-3 space-y-2">{result.resources.map((resource) => <li key={resource.url}><p className="text-sm font-medium text-zinc-900">{resource.label}</p><ExternalLink url={resource.url} /></li>)}</ul>
      </section>

      <section className="rounded border border-zinc-200 bg-zinc-50 p-4 text-xs text-zinc-700">
        <p>{result.disclaimer}</p>
        {result.rules.length > 0 ? (
          <details className="mt-2">
            <summary className="cursor-pointer font-medium">Sources used ({result.rules.length}, last verified {result.rules_version ?? "n/a"})</summary>
            <ul className="mt-2 space-y-1">{result.rules.map((rule) => <li key={rule.rule_key} className="break-all">{rule.rule_key}: {rule.source_url} (verified {rule.verified_on})</li>)}</ul>
          </details>
        ) : null}
      </section>
    </div>
  );
}
