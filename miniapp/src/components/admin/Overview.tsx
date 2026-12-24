"use client";

import { useEffect, useState } from "react";
import { call, type Overview as Data, problem, useAdmin } from "@/lib/admin";
import { timeAgo } from "@/lib/i18n";
import { Badge, card, Head, Kpi, primary, Problem, type Tone } from "./ui";

export function Overview() {
  const { data, error, reload, setError } = useAdmin<Data>("/overview");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const timer = setInterval(reload, 15_000);
    return () => clearInterval(timer);
  }, [reload]);
  if (!data) return error ? <Problem text={error} /> : <p>Loading</p>;

  const seen = data.worker_seen?.at;
  const running = !!seen && Date.now() - Date.parse(seen) < 10 * 60_000;
  const checked = data.summarised + data.fallbacks;
  const failing = data.sources_on - data.sources_ok;
  const state: [string, Tone, string, string][] = [
    ["News collection", running ? "good" : "bad", running ? "Running" : "Not running",
      running ? `Seen ${timeAgo(seen, "en")}` : "Start it with: uv run python -m app.worker"],
    ["Last collection", data.last_cycle ? "good" : "off", data.last_cycle ? "Done" : "Not yet",
      data.last_cycle ? timeAgo(data.last_cycle.at, "en") : ""],
    ["AI", data.ai_off_reason ? "off" : data.ai_last_call_failed ? "bad" : "good",
      data.ai_off_reason ? "Off" : data.ai_last_call_failed ? "Last call failed" : "On",
      data.ai_off_reason ??
        (data.ai_last_call_failed ? "Check GEMINI_API_KEY on the server" : `${data.ai_calls_24h} calls in 24 hours`)],
  ];
  return (
    <div className="space-y-5">
      <Head title="Overview" note="How collection, grouping and summaries are doing.">
        <button className={primary} disabled={busy || data.fetch_requested}
          onClick={async () => {
            setBusy(true);
            try {
              await call("/ingest", "POST");
              await reload();
            } catch (e) {
              setError(problem(e));
            }
            setBusy(false);
          }}>
          {data.fetch_requested ? "Waiting for the worker" : "Collect news now"}
        </button>
      </Head>
      <Problem text={error} />
      <div className="grid grid-cols-[repeat(auto-fit,minmax(165px,1fr))] gap-3">
        <Kpi label="Sources healthy" value={`${data.sources_ok} / ${data.sources_on}`}
          note={failing ? `${failing} not working` : "All working"} tone={failing ? "warn" : "good"} />
        <Kpi label="Reports, last 24 h" value={String(data.items_24h)} note={`${data.items} stored`} />
        <Kpi label="Stories, last 24 h" value={String(data.stories_24h)}
          note={`${data.grouped} of all have 2+ reports`} />
        <Kpi label="Summaries passed check"
          value={checked ? `${Math.round((100 * data.summarised) / checked)}%` : "None yet"}
          note={`${data.fallbacks} fell back to headline`} />
        <Kpi label="AI cost today (estimate)" value={`$${data.ai_spent_today_usd.toFixed(2)}`}
          note={`of $${data.daily_ai_budget_usd.toFixed(2)} limit`} />
        <Kpi label="Readers signed in" value={String(data.users)}
          note={`${data.plus_requests} waiting for Premium`} tone={data.plus_requests ? "warn" : undefined} />
        <Kpi label="Views to approve" value={String(data.views_waiting)}
          note={data.views_waiting ? "Read them under Stories" : "Nothing is waiting"}
          tone={data.views_waiting ? "warn" : undefined} />
      </div>
      <section className={card}>
        <h2 className="mb-2 text-lg font-extrabold">Services</h2>
        {state.map(([name, tone, label, note]) => (
          <div key={name} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-line py-3 not-first-of-type:border-t">
            <span className="w-36 font-semibold">{name}</span>
            <Badge tone={tone}>{label}</Badge>
            <span className="text-sm text-muted">{note}</span>
          </div>
        ))}
      </section>
    </div>
  );
}

const STAGES: Record<string, string> = {
  summarize: "Summary",
  faithfulness: "Summary check",
  ask: "Ask the News",
  views: "Different views",
};

/** Every AI answer we refused to show, and why. */
export function AuditLog() {
  const { data, error } = useAdmin<Data>("/overview");
  return (
    <div className="space-y-5">
      <Head title="Audit log" note="AI answers that failed a check. Readers never saw them." />
      <Problem text={error} />
      {!data && !error && <p>Loading</p>}
      {data?.rejected.length === 0 && <p className={`${card} text-muted`}>Nothing rejected so far.</p>}
      <ul className="space-y-3">
        {data?.rejected.map((r) => (
          <li key={r.id} className={card}>
            <p className="flex flex-wrap items-center gap-3 text-sm text-muted">
              <Badge tone="warn">{STAGES[r.stage] ?? r.stage}</Badge>
              {timeAgo(r.created_at, "en")}
            </p>
            <p className="mt-2 font-semibold">
              {r.issue.unsupported_claims?.join("; ") || r.issue.problem}
            </p>
            <p className="mt-1 text-[15px] text-muted">
              {r.issue.draft?.summary_en ?? r.issue.draft?.answer}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}
