"use client";

import { useCallback, useEffect, useState } from "react";
import { ExternalLink } from "@/components/ExternalLink";
import { request } from "@/lib/applications";
import {
  ACTIVITY_LABELS,
  ACTIVITY_TYPES,
  END_REASONS,
  END_REASON_LABELS,
  MAX_NOTE,
  RESIDENCY,
  RESIDENCY_LABELS,
  VERDICT_LABELS,
  currentMonth,
  dollarsToCents,
  pointsText,
  progressText,
  shiftMonth,
  type Activity,
  type ActivityType,
  type EligibilityResult,
  type EndReason,
  type Residency,
  type Summary
} from "@/lib/support";

type TriState = "" | "yes" | "no";
const tri = (value: TriState): boolean | null => (value === "" ? null : value === "yes");

/**
 * Support Navigator and Jobseeker Support activity log. The questionnaire is sent once to be evaluated and not stored. The log keeps a type, a date
 * and a short note only. All text from the server is rendered as text.
 */
export function SupportPanel() {
  const [residency, setResidency] = useState<Residency>("citizen");
  const [age, setAge] = useState("");
  const [reason, setReason] = useState<EndReason>("retrenched");
  const [months, setMonths] = useState("12");
  const [income, setIncome] = useState("");
  const [propertyAv, setPropertyAv] = useState("");
  const [payout, setPayout] = useState<TriState>("");
  const [unemployed, setUnemployed] = useState<TriState>("");
  const [gradYear, setGradYear] = useState("");
  const [priorWork, setPriorWork] = useState<TriState>("");
  const [result, setResult] = useState<EligibilityResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [activities, setActivities] = useState<Activity[]>([]);
  const [month, setMonth] = useState(currentMonth());
  const [schemeMonth, setSchemeMonth] = useState("");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [type, setType] = useState<ActivityType>("SUBMIT_JOB_APPLICATION");
  const [date, setDate] = useState("");
  const [note, setNote] = useState("");

  const loadLog = useCallback(async () => {
    try {
      const params = new URLSearchParams({ month });
      if (schemeMonth) params.set("scheme_month", schemeMonth);
      const [list, sum] = await Promise.all([
        request<{ items: Activity[] }>(`/support/activities?from=${month}-01&to=${month}-31&page_size=100`),
        request<Summary>(`/support/activities/summary?${params.toString()}`)
      ]);
      setActivities(list.items);
      setSummary(sum);
    } catch {
      /* the navigator works without the log */
    }
  }, [month, schemeMonth]);

  useEffect(() => {
    void loadLog();
  }, [loadLog]);

  async function check() {
    const ageNumber = Number(age);
    const monthsNumber = Number(months);
    if (!Number.isInteger(ageNumber) || ageNumber < 15 || ageNumber > 100) return setError("Enter your age (15 to 100).");
    if (!Number.isInteger(monthsNumber) || monthsNumber < 0 || monthsNumber > 12) return setError("Enter the months you worked in the past 12 months (0 to 12).");
    const incomeCents = income.trim() === "" ? null : dollarsToCents(income);
    if (income.trim() !== "" && incomeCents === null) return setError("Enter your average monthly income in dollars, or leave it empty.");
    const avCents = propertyAv.trim() === "" ? null : dollarsToCents(propertyAv);
    if (propertyAv.trim() !== "" && avCents === null) return setError("Enter the Annual Value in dollars, or leave it empty.");
    const grad = gradYear.trim() === "" ? null : Number(gradYear);
    if (grad !== null && (!Number.isInteger(grad) || grad < 1990 || grad > 2100)) return setError("Enter a graduation year such as 2026, or leave it empty.");
    setError(null);
    try {
      setResult(await request<EligibilityResult>("/support/eligibility", {
        method: "POST",
        body: JSON.stringify({
          residency, age: ageNumber, employment_end_reason: reason, months_worked_past_year: monthsNumber,
          avg_gross_monthly_income_cents: incomeCents, property_annual_value_cents: avCents, received_js_payout_past_3_years: tri(payout),
          currently_unemployed: tri(unemployed), graduated_year: grad, has_prior_work_experience: tri(priorWork)
        })
      }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to check.");
    }
  }

  async function addActivity() {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return setError("Choose the date of the activity.");
    setError(null);
    try {
      await request("/support/activities", { method: "POST", body: JSON.stringify({ activity_type: type, occurred_on: date, note: note.trim() === "" ? null : note.trim() }) });
      setNote("");
      await loadLog();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save.");
    }
  }

  async function remove(id: number) {
    try {
      await request(`/support/activities/${id}`, { method: "DELETE" });
      await loadLog();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to delete.");
    }
  }

  const field = "mt-1 w-full rounded border border-zinc-300 px-3 py-1.5 text-sm";
  const triSelect = (value: TriState, set: (v: TriState) => void) => (
    <select className={field} value={value} onChange={(e) => set(e.target.value as TriState)}>
      <option value="">Not sure / prefer not to say</option><option value="yes">Yes</option><option value="no">No</option>
    </select>
  );
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-zinc-950">Support you may be able to get</h1>
        <p className="mt-1 text-sm text-zinc-700">Answer a few questions to see which Singapore schemes you may qualify for, and keep track of Jobseeker Support activities. Guidance only: the agency decides.</p>
      </header>
      {error ? <p className="rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">{error}</p> : null}

      <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Questions">
        <h2 className="text-lg font-semibold text-zinc-950">About you</h2>
        <p className="mt-1 text-xs text-zinc-600">Your answers are used once to work this out and are not stored.</p>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <label className="text-sm"><span className="font-medium text-zinc-900">Residency</span>
            <select className={field} value={residency} onChange={(e) => setResidency(e.target.value as Residency)}>{RESIDENCY.map((v) => <option key={v} value={v}>{RESIDENCY_LABELS[v]}</option>)}</select></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Age</span><input className={field} inputMode="numeric" value={age} onChange={(e) => setAge(e.target.value)} /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">How did your last job end?</span>
            <select className={field} value={reason} onChange={(e) => setReason(e.target.value as EndReason)}>{END_REASONS.map((v) => <option key={v} value={v}>{END_REASON_LABELS[v]}</option>)}</select></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Months you worked in Singapore in the past 12</span><input className={field} inputMode="numeric" value={months} onChange={(e) => setMonths(e.target.value)} /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Average gross monthly income, past 12 months (S$)</span><input className={field} inputMode="decimal" value={income} onChange={(e) => setIncome(e.target.value)} placeholder="Optional" /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Annual Value of the home you live in (S$)</span><input className={field} inputMode="decimal" value={propertyAv} onChange={(e) => setPropertyAv(e.target.value)} placeholder="Optional" /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Got a Jobseeker Support payout in the past 3 years?</span>{triSelect(payout, setPayout)}</label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Are you looking for work now?</span>{triSelect(unemployed, setUnemployed)}</label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Graduation year (fresh graduates)</span><input className={field} inputMode="numeric" value={gradYear} onChange={(e) => setGradYear(e.target.value)} placeholder="Optional" /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Any full-time work experience before?</span>{triSelect(priorWork, setPriorWork)}</label>
        </div>
        <button className="mt-4 rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white" type="button" onClick={() => void check()}>See what applies</button>
      </section>

      {result ? (
        <section className="space-y-3" aria-label="Results">
          {result.schemes.map((scheme) => (
            <article key={scheme.scheme_key} className="rounded border border-zinc-200 bg-white p-4">
              <h3 className="text-base font-semibold text-zinc-950">{scheme.name}</h3>
              <p className="mt-1 text-sm font-medium text-zinc-900">{VERDICT_LABELS[scheme.verdict]}</p>
              <p className="mt-1 text-sm text-zinc-800">{scheme.summary}</p>
              {scheme.failing_condition ? <p className="mt-1 text-sm text-zinc-700">Condition: {scheme.failing_condition}</p> : null}
              {scheme.official_url ? <div className="mt-2"><ExternalLink url={scheme.official_url} /></div> : null}
              {scheme.rules.length > 0 ? <p className="mt-2 text-xs text-zinc-500">Source verified {scheme.rules[0].verified_on}.</p> : null}
            </article>
          ))}
          <p className="text-xs text-zinc-600">{result.disclaimer}</p>
        </section>
      ) : null}

      <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Jobseeker Support activity log">
        <h2 className="text-lg font-semibold text-zinc-950">Jobseeker Support activity log</h2>
        <p className="mt-1 text-xs text-zinc-600">{summary?.notice}</p>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <button className="rounded border border-zinc-300 px-2 py-1 text-sm" type="button" onClick={() => setMonth(shiftMonth(month, -1))}>Previous month</button>
          <span className="text-sm font-medium text-zinc-900">{month}</span>
          <button className="rounded border border-zinc-300 px-2 py-1 text-sm" type="button" onClick={() => setMonth(shiftMonth(month, 1))}>Next month</button>
          <label className="text-sm"><span className="mr-2 text-zinc-700">Month of the scheme</span>
            <select className="rounded border border-zinc-300 px-2 py-1 text-sm" value={schemeMonth} onChange={(e) => setSchemeMonth(e.target.value)}>
              <option value="">Not set</option>{[1, 2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>Month {n}</option>)}
            </select></label>
        </div>
        {summary ? <p className="mt-3 text-sm font-medium text-zinc-900">{progressText(summary)}</p> : null}
        {summary && summary.items.length > 0 ? <ul className="mt-2 list-disc pl-5 text-sm text-zinc-800">{summary.items.map((i) => <li key={i.activity_type}>{ACTIVITY_LABELS[i.activity_type]}: {pointsText(i)}</li>)}</ul> : null}

        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          <label className="text-sm sm:col-span-2"><span className="font-medium text-zinc-900">Activity</span>
            <select className={field} value={type} onChange={(e) => setType(e.target.value as ActivityType)}>{ACTIVITY_TYPES.map((v) => <option key={v} value={v}>{ACTIVITY_LABELS[v]}</option>)}</select></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Date</span><input className={field} type="date" value={date} onChange={(e) => setDate(e.target.value)} /></label>
          <label className="text-sm"><span className="font-medium text-zinc-900">Note (optional)</span><input className={field} maxLength={MAX_NOTE} value={note} onChange={(e) => setNote(e.target.value)} /></label>
        </div>
        <button className="mt-3 rounded bg-teal-700 px-3 py-1.5 text-sm font-medium text-white" type="button" onClick={() => void addActivity()}>Add to my log</button>
        {activities.length > 0 ? (
          <ul className="mt-4 space-y-2">{activities.map((a) => (
            <li key={a.id} className="flex items-start justify-between gap-3 rounded border border-zinc-200 p-2 text-sm">
              <span className="break-words">{a.occurred_on}: {ACTIVITY_LABELS[a.activity_type]}{a.note ? ` (${a.note})` : ""}</span>
              <button className="shrink-0 rounded border border-zinc-300 px-2 py-0.5 text-xs" type="button" onClick={() => void remove(a.id)}>Delete</button>
            </li>))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}
