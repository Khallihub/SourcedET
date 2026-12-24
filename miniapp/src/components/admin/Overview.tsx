"use client";

import { useEffect, useState } from "react";
import { call, type Overview as Data, problem, useAdmin } from "@/lib/admin";
import { timeAgo } from "@/lib/i18n";
import { primary, Problem } from "./ui";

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
  const ai = data.ai_off_reason
    ? `Off: ${data.ai_off_reason}`
    : data.ai_last_call_failed
      ? "On, but the last call failed. Check the server's Claude access."
      : "On";
  const facts: [string, string][] = [
    ["News collection", running ? `Running, seen ${timeAgo(seen, "en")}` : "Not running"],
    ["Last collection", data.last_cycle ? timeAgo(data.last_cycle.at, "en") : "Not yet"],
    ["Reports stored", String(data.items)],
    ["Stories", `${data.stories}, of which ${data.grouped} have several reports`],
    ["Stories with a checked summary", String(data.summarised)],
    ["AI", ai],
    ["AI calls in 24 hours", String(data.ai_calls_24h)],
    ["AI cost today (estimate)", `$${data.ai_spent_today_usd.toFixed(2)}`],
  ];
  return (
    <div className="space-y-5">
      <Problem text={error} />
      {!running && (
        <p>
          Start the worker with <code>uv run python -m app.worker</code>, or no news is collected.
        </p>
      )}
      <dl className="rounded-xl bg-surface">
        {facts.map(([name, value]) => (
          <div key={name} className="flex justify-between gap-6 border-line px-4 py-3 not-first:border-t">
            <dt className="flex-none max-w-[45%] [overflow-wrap:normal] text-muted">{name}</dt>
            <dd className="text-right font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      <button
        className={primary}
        disabled={busy || data.fetch_requested}
        onClick={async () => {
          setBusy(true);
          try {
            await call("/ingest", "POST");
            await reload();
          } catch (e) {
            setError(problem(e));
          }
          setBusy(false);
        }}
      >
        {data.fetch_requested ? "Waiting for the worker" : "Collect news now"}
      </button>

      <section>
        <h2 className="mb-2 text-lg font-bold">AI answers we did not show</h2>
        {data.rejected.length === 0 && <p className="text-muted">None so far.</p>}
        <ul className="space-y-2">
          {data.rejected.map((r) => (
            <li key={r.id} className="rounded-xl bg-surface px-4 py-3">
              <p className="text-sm text-muted">
                {r.stage}, {timeAgo(r.created_at, "en")}
              </p>
              <p className="font-semibold">
                {r.issue.unsupported_claims?.join("; ") || r.issue.problem}
              </p>
              <p>{r.issue.draft?.summary_en ?? r.issue.draft?.answer}</p>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
