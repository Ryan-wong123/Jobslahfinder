"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { request } from "@/lib/applications";
import { FIT_BAND_LABELS, ratioText, replyText, weekLabel, type PersonalInsights } from "@/lib/personalInsights";

/** Your own search in numbers. Counts and dates only; no job text is read. Wording is descriptive and never predicts an outcome. */
export function PersonalInsightsPanel() {
  const [data, setData] = useState<PersonalInsights | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [days, setDays] = useState("14");
  const [saved, setSaved] = useState(false);

  const load = useCallback(async () => {
    try {
      const result = await request<PersonalInsights>("/insights/me");
      setData(result);
      setDays(String(result.no_reply_share.after_days));
      setError(null);
    } catch {
      setError("Your insights could not be loaded. Please sign in and try again.");
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  async function saveDays() {
    setSaved(false);
    const value = Number(days);
    if (!Number.isInteger(value) || value < 7 || value > 60) return setError("Choose a whole number of days from 7 to 60.");
    try {
      await request("/insights/me/settings", { method: "PATCH", body: JSON.stringify({ no_reply_days: value }) });
      setSaved(true);
      await load();
    } catch {
      setError("The setting could not be saved.");
    }
  }

  if (error && !data) return <p role="alert" className="text-sm text-red-800">{error}</p>;
  if (!data) return <p className="text-sm text-zinc-600">Loading your insights...</p>;
  const maxWeek = Math.max(1, data.weekly_activity.goal_per_week ?? 0, ...data.weekly_activity.weeks.map((w) => w.applied));
  return (
    <div className="space-y-8">
      <header>
        <h1 className="text-2xl font-bold text-zinc-900">My search in numbers</h1>
        <p className="mt-1 text-sm text-zinc-600">{data.notice} Only you can see this page. <Link className="underline" href="/insights">Singapore market trends</Link></p>
      </header>
      {error && <p role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}

      <section aria-labelledby="funnel">
        <h2 id="funnel" className="text-lg font-semibold">Where your applications got to</h2>
        <table className="mt-2 w-full max-w-md text-sm">
          <tbody>
            {([["Saved", data.funnel.saved], ["Applied", data.funnel.applied], ["Reached an interview", data.funnel.interviewing], ["Reached an offer", data.funnel.offer], ["Rejected", data.funnel.rejected], ["Withdrawn", data.funnel.withdrawn]] as const).map(([label, value]) => (
              <tr key={label} className="border-b border-zinc-200"><th scope="row" className="py-1 pr-4 text-left font-normal">{label}</th><td className="py-1 text-right font-semibold">{value}</td></tr>
            ))}
          </tbody>
        </table>
      </section>

      <section aria-labelledby="reply">
        <h2 id="reply" className="text-lg font-semibold">Waiting for a reply</h2>
        <p className="mt-1 text-sm text-zinc-700">{replyText(data.median_days_to_first_reply)}</p>
        <p className="mt-2 text-sm text-zinc-700">
          Applied more than {data.no_reply_share.after_days} days ago with no reply yet: {ratioText(data.no_reply_share)}. &quot;No reply yet&quot; is not a rejection; the company may still answer.
        </p>
        <div className="mt-2 flex items-end gap-2 text-sm">
          <label>Show &quot;no reply yet&quot; after (days)
            <input className="ml-2 w-20 rounded-md border border-zinc-300 px-2 py-1" inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} />
          </label>
          <button type="button" onClick={saveDays} className="rounded-md bg-zinc-900 px-3 py-1 text-white">Save</button>
          {saved && <span role="status" className="text-teal-700">Saved</span>}
        </div>
      </section>

      <section aria-labelledby="weekly">
        <h2 id="weekly" className="text-lg font-semibold">Applications sent each week</h2>
        <p className="text-sm text-zinc-600">{data.weekly_activity.goal_per_week ? `Your weekly goal is ${data.weekly_activity.goal_per_week}.` : "You have not set a weekly goal."}</p>
        <ul className="mt-2 space-y-1">
          {data.weekly_activity.weeks.map((week) => (
            <li key={week.week_start} className="flex items-center gap-2 text-sm">
              <span className="w-16 text-zinc-600">{weekLabel(week.week_start)}</span>
              <span aria-hidden="true" className="h-3 rounded bg-teal-700" style={{ width: `${(week.applied / maxWeek) * 60}%`, minWidth: week.applied ? 4 : 0 }} />
              <span className="font-semibold">{week.applied}</span>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="fit">
        <h2 id="fit" className="text-lg font-semibold">Fit check score and interviews</h2>
        <p className="text-sm text-zinc-600">{data.fit_vs_outcome.note}</p>
        <ul className="mt-2 space-y-1 text-sm">
          {data.fit_vs_outcome.bands.map((band) => (
            <li key={band.band}>{FIT_BAND_LABELS[band.band]}: reached an interview {ratioText(band)}</li>
          ))}
        </ul>
      </section>
    </div>
  );
}
