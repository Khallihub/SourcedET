"use client";

import { useState } from "react";
import { type AdminStory, call, problem, useAdmin } from "@/lib/admin";
import { timeAgo } from "@/lib/i18n";
import { ViewsReview } from "./ViewsReview";
import { Badge, card, field, Head, Problem, quiet } from "./ui";

export function Stories() {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [grouped, setGrouped] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const { data, error, reload, setError } = useAdmin<AdminStory[]>(
    `/stories?${new URLSearchParams({ q: query, grouped: String(grouped), waiting: String(waiting) })}`,
  );
  const act = async (work: () => Promise<unknown>) => {
    try {
      await work();
      await reload();
    } catch (e) {
      setError(problem(e));
    }
  };
  return (
    <div className="space-y-4">
      <Head title="Stories" note="Fix a wrong group, approve different views, or hide a story from readers." />
      <form className="flex gap-2.5"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(search);
        }}>
        <input className={field} type="search" aria-label="Search headlines"
          placeholder="Search headlines" maxLength={100} value={search}
          onChange={(e) => setSearch(e.target.value)} />
        <button className={quiet}>Search</button>
      </form>
      <label className="flex min-h-11 items-center gap-3">
        <input type="checkbox" className="size-5 accent-(--switch)" checked={grouped}
          onChange={(e) => setGrouped(e.target.checked)} />
        Only stories with several reports
      </label>
      <label className="flex min-h-11 items-center gap-3">
        <input type="checkbox" className="size-5 accent-(--switch)" checked={waiting}
          onChange={(e) => setWaiting(e.target.checked)} />
        Only stories with views to approve
      </label>
      <Problem text={error} />
      {!data && !error && <p>Loading</p>}
      {data?.length === 0 && <p className="text-muted">{waiting ? "No views are waiting." : "No stories match."}</p>}
      {data?.map((s) => {
        const visible = s.is_news && !s.hidden;
        return (
          <div key={s.id} className={card}>
            <p className="mb-2 flex flex-wrap items-center gap-2 text-[13px] text-muted">
              <Badge tone={visible ? "good" : "off"}>
                {visible ? "Shown" : s.hidden ? "Hidden by an admin" : "Hidden: the AI says it is not news"}
              </Badge>
              {timeAgo(s.updated_at, "en")}
            </p>
            <p className="font-bold">{s.headline}</p>
            <ul className="mt-2 space-y-2">
              {s.items.map((i) => (
                <li key={i.id} className="flex items-center justify-between gap-3">
                  <a href={i.url} target="_blank" rel="noopener noreferrer" className="text-accent">
                    {i.publisher}
                    {s.items.length > 1 && `: ${i.title}`}
                  </a>
                  {s.items.length > 1 && (
                    <button className={`${quiet} flex-none`}
                      onClick={() => act(() => call(`/stories/${s.id}/split/${i.id}`, "POST"))}>
                      Split off
                    </button>
                  )}
                </li>
              ))}
            </ul>
            <button className={`${quiet} mt-3 mr-2.5`}
              onClick={() => act(() => call(`/stories/${s.id}`, "PATCH", { hidden: visible }))}>
              {visible ? "Hide from readers" : "Show to readers"}
            </button>
            {visible && (
              <button className={`${quiet} mt-3`} disabled={s.views_status === "pending"}
                onClick={() => act(() => call(`/stories/${s.id}/views`, "POST"))}>
                {{
                  none: "Find different views",
                  pending: "Looking for views",
                  ok: "Look for views again",
                  empty: "No clear views found. Try again",
                }[s.views_status]}
              </button>
            )}
            <ViewsReview story={s} act={act} />
          </div>
        );
      })}
    </div>
  );
}
