"use client";

import { useEffect, useState } from "react";
import { call, problem, type Settings, useAdmin } from "@/lib/admin";
import { TOPICS } from "@/lib/i18n";
import { Field, field, primary, Problem, quiet } from "./ui";

type NumberKey = {
  [K in keyof Settings]: Settings[K] extends number ? K : never;
}[keyof Settings];
type Row = { key: NumberKey; label: string; help: string; min: number; max: number; step?: number };

const AI: Row[] = [
  { key: "daily_ai_budget_usd", label: "Daily AI budget (US dollars)", min: 0, max: 500, step: 0.5,
    help: "At this estimated cost the AI stops until midnight. Stories then show original headlines." },
  { key: "summaries_per_cycle", label: "Summaries per collection", min: 0, max: 100,
    help: "Stories carried by several outlets come first." },
];
const ASK: Row[] = [
  { key: "ask_per_user_per_day", label: "Questions per person per day", min: 0, max: 500, help: "" },
  { key: "ask_min_similarity", label: "How close a report must be to a question", min: 0, max: 1,
    step: 0.01, help: "Higher means more honest \"we do not know\" answers." },
];
const GROUPING: Row[] = [
  { key: "sim_auto_merge", label: "Join automatically from", min: 0, max: 1, step: 0.01,
    help: "Reports at least this similar become one story without asking the AI." },
  { key: "sim_ask_llm", label: "Ask the AI from", min: 0, max: 1, step: 0.01,
    help: "Between the two values the AI decides. Below this, reports stay apart." },
  { key: "cluster_window_hours", label: "Compare reports within (hours)", min: 6, max: 168, help: "" },
];
const FEED: Row[] = [
  { key: "story_max_age_days", label: "Show stories for (days)", min: 1, max: 90, help: "" },
  { key: "source_quiet_hours", label: "Call a source quiet after (hours)", min: 1, max: 720,
    help: "Marks sources that still answer but have nothing new." },
];

export function SettingsForm() {
  const { data, error, setError } = useAdmin<{ settings: Settings; all_topics: string[] }>("/settings");
  const [form, setForm] = useState<Settings | null>(null);
  const [words, setWords] = useState("");
  const [note, setNote] = useState("");
  useEffect(() => {
    if (!data) return;
    setForm(data.settings);
    setWords(data.settings.blocked_words.join("\n"));
  }, [data]);
  if (!data || !form) return error ? <Problem text={error} /> : <p>Loading</p>;

  const set = (part: Partial<Settings>) => {
    setForm({ ...form, ...part });
    setNote("");
  };
  const move = (index: number, by: number) => {
    const next = [...form.topics];
    const [topic] = next.splice(index, 1);
    if (topic) next.splice(index + by, 0, topic);
    set({ topics: next });
  };
  const numbers = (rows: Row[]) =>
    rows.map((r) => (
      <Field key={r.key} label={r.label} help={r.help}>
        <input className={field} type="number" required min={r.min} max={r.max} step={r.step ?? 1}
          value={Number.isNaN(form[r.key]) ? "" : form[r.key]}
          onChange={(e) => set({ [r.key]: e.target.valueAsNumber })} />
      </Field>
    ));
  const toggle = (key: "ai_enabled" | "ask_enabled", label: string) => (
    <label className="flex min-h-11 items-center gap-3 font-semibold">
      <input type="checkbox" className="size-5 accent-(--button)" checked={form[key]}
        onChange={(e) => set({ [key]: e.target.checked })} />
      {label}
    </label>
  );
  const box = "space-y-4 rounded-xl bg-surface p-4";
  const off = data.all_topics.filter((x) => !form.topics.includes(x));

  return (
    <form className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        const blocked_words = words.split("\n").map((w) => w.trim()).filter(Boolean);
        try {
          await call("/settings", "PUT", { ...form, blocked_words });
          setError(null);
          setNote("Saved. The next collection uses these settings.");
        } catch (problemFound) {
          setNote("");
          setError(problem(problemFound));
        }
      }}>
      <section className={box}>
        <h2 className="text-lg font-bold">AI</h2>
        {toggle("ai_enabled", "Use AI for grouping, summaries and answers")}
        {numbers(AI)}
        <p className="text-sm text-muted">
          The check of every summary against its sources cannot be switched off.
        </p>
      </section>
      <section className={box}>
        <h2 className="text-lg font-bold">Ask the News</h2>
        {toggle("ask_enabled", "Let readers ask questions")}
        {numbers(ASK)}
      </section>
      <section className={box}>
        <h2 className="text-lg font-bold">Grouping reports into stories</h2>
        {numbers(GROUPING)}
      </section>
      <section className={box}>
        <h2 className="text-lg font-bold">Feed</h2>
        {numbers(FEED)}
        <fieldset>
          <legend className="mb-1 text-sm font-semibold">Topic buttons, in this order</legend>
          {form.topics.map((key, i) => (
            <div key={key} className="flex items-center gap-2 py-1">
              <span className="grow">{TOPICS[key]?.en ?? key}</span>
              <button type="button" className={quiet} disabled={i === 0} onClick={() => move(i, -1)}
                aria-label={`Move ${TOPICS[key]?.en} up`}>
                Up
              </button>
              <button type="button" className={quiet} disabled={i === form.topics.length - 1}
                onClick={() => move(i, 1)} aria-label={`Move ${TOPICS[key]?.en} down`}>
                Down
              </button>
              <button type="button" className={quiet} aria-label={`Hide ${TOPICS[key]?.en}`}
                onClick={() => set({ topics: form.topics.filter((x) => x !== key) })}>
                Hide
              </button>
            </div>
          ))}
          {off.map((key) => (
            <div key={key} className="flex items-center gap-2 py-1 text-muted">
              <span className="grow">{TOPICS[key]?.en ?? key}</span>
              <button type="button" className={quiet} aria-label={`Show ${TOPICS[key]?.en}`}
                onClick={() => set({ topics: [...form.topics, key] })}>
                Show
              </button>
            </div>
          ))}
        </fieldset>
        <Field label="Blocked words, one per line"
          help="New reports that contain one are not stored. Useful for adverts the filter misses.">
          <textarea className={`${field} py-2`} rows={4} value={words}
            onChange={(e) => {
              setWords(e.target.value);
              setNote("");
            }} />
        </Field>
      </section>
      <Problem text={error} />
      <div className="flex items-center gap-4">
        <button className={primary}>Save settings</button>
        <p aria-live="polite">{note}</p>
      </div>
    </form>
  );
}
