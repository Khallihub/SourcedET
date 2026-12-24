"use client";

import { useState } from "react";
import { type AdminUser, call, type Payment, problem, useAdmin } from "@/lib/admin";
import { timeAgo } from "@/lib/i18n";
import { Avatar } from "../Avatar";
import { Badge, field, Head, pick, Problem, quiet } from "./ui";

const SHOW = { all: "Everyone", requests: "Asked for Premium", plus: "Premium", blocked: "Blocked" };
const date = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { dateStyle: "medium" });

export function Users() {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [show, setShow] = useState<keyof typeof SHOW>("all");
  const { data, error, reload, setError } = useAdmin<AdminUser[]>(
    `/users?${new URLSearchParams({ q: query, show })}`,
  );
  const act = async (work: () => Promise<unknown>) => {
    try {
      await work();
      await reload();
    } catch (e) {
      setError(problem(e));
    }
  };
  const change = (u: AdminUser, body: object) => act(() => call(`/users/${u.id}`, "PATCH", body));
  const name = (u: AdminUser) => `${u.first_name} ${u.last_name}`.trim() || `User ${u.id}`;

  return (
    <div className="space-y-5">
      <Head title="Users" note="Readers who opened the app in Telegram, and their plans." />
      <div className="flex flex-wrap gap-2.5">
        <form className="flex min-w-60 flex-1 gap-2.5"
          onSubmit={(e) => {
            e.preventDefault();
            setQuery(search);
          }}>
          <input className={field} type="search" maxLength={60} aria-label="Search by name, username or ID"
            placeholder="Name, username or ID" value={search} onChange={(e) => setSearch(e.target.value)} />
          <button className={quiet}>Search</button>
        </form>
      </div>
      <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
        {Object.entries(SHOW).map(([key, label]) => (
          <button key={key} className={pick} aria-pressed={show === key}
            onClick={() => setShow(key as keyof typeof SHOW)}>
            {label}
          </button>
        ))}
      </div>
      <Problem text={error} />
      {!data && !error && <p>Loading</p>}
      {data?.length === 0 && (
        <p className="rounded-[18px] border border-line bg-surface p-5 text-muted">
          No readers here. They appear after opening the app in Telegram.
        </p>
      )}
      <ul className="overflow-hidden rounded-[18px] border border-line bg-surface empty:hidden">
        {data?.map((u) => (
          <li key={u.id} className="flex flex-wrap items-center gap-x-4 gap-y-3 border-line px-5 py-4 not-first:border-t hover:bg-page/40">
            <Avatar name={name(u)} photo={u.photo_url} />
            <div className="min-w-44 flex-1">
              <p className="font-bold">{name(u)}</p>
              <p className="text-[13px] text-muted">
                {[u.username && `@${u.username}`, u.occupation, u.city].filter(Boolean).join(" · ") || `ID ${u.id}`}
              </p>
              <p className="text-[13px] text-muted">
                {u.last_seen_at ? `Seen ${timeAgo(u.last_seen_at, "en")}` : "Never signed in"},{" "}
                {u.questions_24h} questions in 24 h
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {u.blocked && <Badge tone="bad">Blocked</Badge>}
              {u.plus_requested_at && <Badge tone="warn">Asked for Premium {timeAgo(u.plus_requested_at, "en")}</Badge>}
              <Badge tone={u.plan === "plus" ? "good" : "off"}>
                {u.plan === "plus" ? `Premium ${u.plan_until ? `until ${date(u.plan_until)}` : ""}` : "Free"}
              </Badge>
            </div>
            <div className="flex flex-wrap gap-2">
              <button className={quiet} onClick={() => change(u, { plan: "plus", plus_days: 30 })}>
                {u.plan === "plus" ? "Renew: 30 days from today" : "Give Premium for 30 days"}
              </button>
              {(u.plan === "plus" || u.plus_requested_at) && (
                <button className={quiet} onClick={() => change(u, { plan: "free" })}>
                  {u.plan === "plus" ? "End Premium" : "Decline"}
                </button>
              )}
              <button className={quiet} onClick={() => change(u, { blocked: !u.blocked })}>
                {u.blocked ? "Unblock" : "Block"}
              </button>
              <button className={quiet}
                onClick={() => {
                  if (confirm(`Delete the profile, choices and plan of ${name(u)}? This cannot be undone.`))
                    void act(() => call(`/users/${u.id}`, "DELETE"));
                }}>
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
      <Payments />
    </div>
  );
}

const PAID = { paid: "good", pending: "warn", failed: "bad" } as const;

function Payments() {
  const { data, error } = useAdmin<Payment[]>("/payments");
  if (!error && !data?.length) return null;
  return (
    <section>
      <h2 className="mb-2 font-bold">Latest payments</h2>
      <Problem text={error} />
      <ul className="overflow-hidden rounded-[18px] border border-line bg-surface empty:hidden">
        {data?.map((p) => (
          <li key={p.tx_ref} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-line px-5 py-3 text-sm not-first:border-t">
            <span className="min-w-44 flex-1">
              <b>{p.name || (p.telegram_user_id ? `User ${p.telegram_user_id}` : "Deleted reader")}</b>
              <span className="block text-[13px] text-muted">{p.tx_ref} · {timeAgo(p.created_at, "en")}</span>
            </span>
            <span>{p.amount_birr} birr</span>
            {p.test && <Badge tone="off">Test, no real money</Badge>}
            <Badge tone={PAID[p.status]}>{{ paid: "Paid", pending: "Not paid yet", failed: "Failed" }[p.status]}</Badge>
          </li>
        ))}
      </ul>
    </section>
  );
}
