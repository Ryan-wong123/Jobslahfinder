"use client";

import { useCallback, useEffect, useState } from "react";
import { formatDateTime } from "@/lib/api";
import { request } from "@/lib/applications";
import {
  MAX_NOTE_CHARS,
  MAX_TARGET,
  MIN_TARGET,
  RATING_LABELS,
  progressPercent,
  type CheckIn,
  type Routine
} from "@/lib/routine";

/**
 * Weekly goal, progress, streak, private check-ins and the nudge and email switches. Every string from the server
 * is rendered as plain text. Wording stays supportive and never pressures the user.
 */
export function RoutinePanel() {
  const [routine, setRoutine] = useState<Routine | null>(null);
  const [checkIns, setCheckIns] = useState<CheckIn[]>([]);
  const [target, setTarget] = useState("5");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [rating, setRating] = useState(3);
  const [note, setNote] = useState("");
  const [pending, setPending] = useState(false);

  const load = useCallback(async () => {
    try {
      const [view, list] = await Promise.all([
        request<Routine>("/routine"),
        request<CheckIn[]>("/routine/check-ins?page_size=50")
      ]);
      setRoutine(view);
      setTarget(String(view.target_per_week));
      setCheckIns(list);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load your routine.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function save(changes: Partial<Pick<Routine, "nudges_enabled" | "email_reminders_enabled">>, nextTarget?: number) {
    if (!routine) return;
    setError(null);
    setSaved(false);
    try {
      const view = await request<Routine>("/routine/goal", {
        method: "PUT",
        body: JSON.stringify({ target_per_week: nextTarget ?? routine.target_per_week, ...changes })
      });
      setRoutine(view);
      setTarget(String(view.target_per_week));
      setSaved(true);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save.");
    }
  }

  function saveTarget() {
    const value = Number(target);
    if (!Number.isInteger(value) || value < MIN_TARGET || value > MAX_TARGET) {
      setError(`Choose a whole number from ${MIN_TARGET} to ${MAX_TARGET}.`);
      return;
    }
    void save({}, value);
  }

  async function addCheckIn() {
    setPending(true);
    setError(null);
    try {
      const created = await request<CheckIn>("/routine/check-ins", {
        method: "POST",
        body: JSON.stringify({ rating, note: note.trim() === "" ? null : note.trim() })
      });
      setCheckIns((current) => [created, ...current]);
      setNote("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save your check-in.");
    } finally {
      setPending(false);
    }
  }

  async function removeCheckIn(id: number) {
    setError(null);
    try {
      await request(`/routine/check-ins/${id}`, { method: "DELETE" });
      setCheckIns((current) => current.filter((item) => item.id !== id));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to delete the check-in.");
    }
  }

  if (!routine) {
    return error ? <p className="text-sm text-amber-900" role="alert">{error}</p> : <p className="text-sm text-zinc-600">Loading...</p>;
  }
  const percent = progressPercent(routine.applied_this_week, routine.target_per_week);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-zinc-950">Your routine</h1>
      {error ? <p className="rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">{error}</p> : null}

      <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Weekly goal">
        <h2 className="text-lg font-semibold text-zinc-950">This week</h2>
        <p className="mt-1 text-sm text-zinc-700">
          {routine.applied_this_week} of {routine.target_per_week} applications ({routine.week_start} to {routine.week_end})
        </p>
        <div className="mt-2 h-2 w-full rounded bg-zinc-100" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} aria-label="Weekly progress">
          <div className="h-2 rounded bg-teal-600" style={{ width: `${percent}%` }} />
        </div>
        {routine.goal_met ? <p className="mt-2 text-sm text-teal-800">You have reached this week&apos;s goal.</p> : null}
        <p className="mt-3 text-sm text-zinc-800">{routine.streak_message}</p>
        <div className="mt-4 flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="block font-medium text-zinc-900">Weekly goal</span>
            <input className="mt-1 w-24 rounded border border-zinc-300 px-3 py-1.5" type="number" min={MIN_TARGET} max={MAX_TARGET} value={target} onChange={(event) => setTarget(event.target.value)} />
          </label>
          <button className="rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white" type="button" onClick={saveTarget}>Save goal</button>
          {saved ? <span className="text-sm text-teal-800" role="status">Saved.</span> : null}
        </div>
      </section>

      <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Reminders and nudges">
        <h2 className="text-lg font-semibold text-zinc-950">Reminders and nudges</h2>
        <label className="mt-3 flex items-start gap-2 text-sm text-zinc-800">
          <input className="mt-1" type="checkbox" checked={routine.nudges_enabled} onChange={(event) => void save({ nudges_enabled: event.target.checked })} />
          <span>Gentle weekly nudges. Turning this off never stops the follow-up reminders you set on a job.</span>
        </label>
        <label className="mt-3 flex items-start gap-2 text-sm text-zinc-800">
          <input className="mt-1" type="checkbox" checked={routine.email_reminders_enabled} onChange={(event) => void save({ email_reminders_enabled: event.target.checked })} />
          <span>Email me reminders and nudges. Emails never contain your notes, check-ins or job text.</span>
        </label>
        {routine.nudge ? <p className="mt-3 rounded bg-zinc-50 p-3 text-sm text-zinc-700">{routine.nudge}</p> : null}
      </section>

      <section className="rounded border border-zinc-200 bg-white p-5" aria-label="Check-ins">
        <h2 className="text-lg font-semibold text-zinc-950">How is your search feeling?</h2>
        <p className="mt-1 text-sm text-zinc-600">Check-ins are private: only you can see them, and they are deleted with your account.</p>
        <fieldset className="mt-3">
          <legend className="sr-only">Rating</legend>
          <div className="flex flex-wrap gap-3 text-sm">
            {[1, 2, 3, 4, 5].map((value) => (
              <label key={value} className="flex items-center gap-1">
                <input type="radio" name="rating" checked={rating === value} onChange={() => setRating(value)} />
                {RATING_LABELS[value]}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="mt-3 block text-sm">
          <span className="font-medium text-zinc-900">Note (optional)</span>
          <textarea className="mt-1 w-full rounded border border-zinc-300 px-3 py-2" rows={3} maxLength={MAX_NOTE_CHARS} value={note} onChange={(event) => setNote(event.target.value)} />
        </label>
        <button className="mt-2 rounded bg-zinc-950 px-3 py-1.5 text-sm font-medium text-white disabled:bg-zinc-400" disabled={pending} type="button" onClick={addCheckIn}>Save check-in</button>
        <ul className="mt-4 space-y-3">
          {checkIns.map((item) => (
            <li key={item.id} className="rounded border border-zinc-200 p-3 text-sm">
              <p className="text-xs text-zinc-500">{formatDateTime(item.created_at)}</p>
              <p className="font-medium text-zinc-900">{RATING_LABELS[item.rating] ?? item.rating}</p>
              {item.note ? <p className="mt-1 whitespace-pre-wrap break-words text-zinc-700">{item.note}</p> : null}
              <button className="mt-2 text-red-700 underline" type="button" onClick={() => void removeCheckIn(item.id)}>Delete</button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
