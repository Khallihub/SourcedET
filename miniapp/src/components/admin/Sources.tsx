"use client";

import { useState } from "react";
import { call, problem, type Source, type SourceInput, useAdmin } from "@/lib/admin";
import { timeAgo } from "@/lib/i18n";
import { Icon } from "../Icon";
import { OutletMark } from "../OutletMark";
import { Badge, card, Field, field, Head, Kpi, primary, Problem, quiet, Switch, type Tone } from "./ui";

type Preview = { count: number; items: { title: string; url: string; published_at: string }[] };

const EMPTY: SourceInput = {
  name: "",
  publisher: "",
  type: "rss",
  url: "",
  lang: "en",
  enabled: true,
  fetch_minutes: 10,
  link_selector: "",
};
const ADDRESS: Record<string, string> = {
  rss: "The feed address, such as https://addisfortune.news/feed/",
  telegram: "A public channel name or link, such as t.me/addisstandardeng",
  webpage: "The page that lists the newest headlines",
};

const ABOUT: Record<string, string> = {
  rss: "Fastest and most reliable",
  telegram: "Public channels, no login",
  webpage: "For sites without a feed",
};

const toInput = (s: Source): SourceInput => ({
  name: s.name,
  publisher: s.publisher,
  type: s.type,
  url: s.url,
  lang: s.lang,
  enabled: s.enabled,
  fetch_minutes: s.fetch_minutes,
  link_selector: s.link_selector ?? "",
});

function Editor(props: {
  source: Source | null;
  types: Record<string, string>;
  onDone: () => void;
  onCancel: () => void;
}) {
  const [form, setForm] = useState<SourceInput>(props.source ? toInput(props.source) : EMPTY);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"test" | "save" | null>(null);
  const set = (part: Partial<SourceInput>) => {
    setForm({ ...form, ...part });
    if ("url" in part || "type" in part || "link_selector" in part) setPreview(null);
  };
  const body = { ...form, publisher: form.publisher.trim() || form.name };

  async function run(what: "test" | "save") {
    setBusy(what);
    setError(null);
    try {
      if (what === "test") setPreview(await call<Preview>("/sources/preview", "POST", body));
      else if (props.source) await call(`/sources/${props.source.id}`, "PUT", body);
      else await call("/sources", "POST", body);
      if (what === "save") return props.onDone();
    } catch (e) {
      setError(problem(e));
      if (what === "test") setPreview(null);
    }
    setBusy(null);
  }

  return (
    <form
      className={`space-y-4 ${card}`}
      onSubmit={(e) => {
        e.preventDefault();
        void run("save");
      }}
    >
      <h2 className="text-lg font-extrabold">
        {props.source ? `Edit ${props.source.name}` : "Add a source"}
      </h2>
      <p className="-mt-3 text-[13px] text-muted">
        Public pages only. We keep the headline, a short excerpt, the link and a link to the picture.
      </p>
      <fieldset className="grid gap-2.5 sm:grid-cols-3">
        <legend className="mb-1.5 text-[13px] font-semibold">Type</legend>
        {Object.entries(props.types).map(([key, label]) => (
          <button key={key} type="button" aria-pressed={form.type === key} onClick={() => set({ type: key })}
            className="rounded-[14px] border-2 border-line px-3.5 py-3 text-left aria-pressed:border-accent aria-pressed:bg-soft">
            <span className="block text-sm font-bold">{label}</span>
            <span className="block text-[13px] text-muted">{ABOUT[key]}</span>
          </button>
        ))}
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name">
          <input className={field} required minLength={2} maxLength={60} value={form.name}
            onChange={(e) => set({ name: e.target.value })} />
        </Field>
        <Field label="Outlet" help="Feeds of one outlet share this name. Empty means same as the name.">
          <input className={field} maxLength={60} value={form.publisher}
            onChange={(e) => set({ publisher: e.target.value })} />
        </Field>
        <Field label="Main language">
          <select className={field} value={form.lang}
            onChange={(e) => set({ lang: e.target.value as SourceInput["lang"] })}>
            <option value="en">English</option>
            <option value="am">Amharic</option>
            <option value="mixed">Both</option>
          </select>
        </Field>
        <Field label="Check for news every (minutes)">
          <input className={field} type="number" min={5} max={1440} required value={form.fetch_minutes}
            onChange={(e) => set({ fetch_minutes: e.target.valueAsNumber || 0 })} />
        </Field>
      </div>
      <Field label="Address" help={ADDRESS[form.type]}>
        <input className={field} required value={form.url}
          onChange={(e) => set({ url: e.target.value })} />
      </Field>
      {form.type === "webpage" && (
        <Field label="Link selector (optional)"
          help="A CSS selector for the headline links, such as h2 a. Empty uses every long link.">
          <input className={field} value={form.link_selector}
            onChange={(e) => set({ link_selector: e.target.value })} />
        </Field>
      )}
      <Problem text={error} />
      {preview && (
        <div aria-live="polite" className="rounded-xl bg-soft p-3.5 text-sm">
          <p className="font-bold">
            {preview.count} reports would come in{preview.count > 0 && ". The newest:"}
          </p>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {preview.items.map((i) => (
              <li key={i.url}>
                {i.title} <span className="text-muted">({timeAgo(i.published_at, "en")})</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={quiet} disabled={!!busy || !form.url || !form.name}
          onClick={() => run("test")}>
          {busy === "test" ? "Reading the source" : "Test"}
        </button>
        <button className={primary} disabled={!!busy}>
          {busy === "save" ? "Saving" : "Save source"}
        </button>
        <button type="button" className={quiet} onClick={props.onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function state(s: Source): [Tone, string, string] {
  if (!s.enabled) return ["off", "Paused", ""];
  if (s.status === "error") return ["bad", "Failing", s.last_error ?? ""];
  if (s.status === "unknown") return ["off", "Not read yet", ""];
  if (s.quiet) return ["warn", "Quiet", `Newest report: ${timeAgo(s.newest_item_at ?? "", "en")}`];
  return ["good", "Works", ""];
}

/** The colour of a source type, as on the type buttons' tags. */
const TYPE_COLORS: Record<string, string> = { telegram: "#0f4c81", rss: "#9a3412", webpage: "#4338ca" };

const LANG = { am: "AM", en: "EN", mixed: "Both" };

export function Sources() {
  const { data, error, reload, setError } = useAdmin<{
    sources: Source[];
    types: Record<string, string>;
  }>("/sources");
  const [editing, setEditing] = useState<string | null>(null); // a source id, or "new"
  const [asked, setAsked] = useState(false); // the worker was told to collect now
  if (!data) return error ? <Problem text={error} /> : <p>Loading</p>;

  const act = async (work: () => Promise<unknown>) => {
    try {
      await work();
      await reload();
    } catch (e) {
      setError(problem(e));
    }
  };
  const done = () => {
    setEditing(null);
    void reload();
  };
  const remove = (s: Source) => {
    const text = `Remove ${s.name} and its ${s.item_count} reports? To keep them, switch it off instead.`;
    if (confirm(text)) void act(() => call(`/sources/${s.id}`, "DELETE"));
  };
  const on = data.sources.filter((s) => s.enabled);
  const count = (tone: Tone) => on.filter((s) => state(s)[0] === tone).length;
  const troubled = [
    [count("warn"), "quiet"], [count("bad"), "failing"], [data.sources.length - on.length, "paused"],
  ].filter(([n]) => n).map(([n, word]) => `${n} ${word}`).join(" · ");
  const reports = on.reduce((n, s) => n + s.items_24h, 0);
  const edited = data.sources.find((s) => s.id === editing) ?? null;

  return (
    <div className="space-y-5">
      <Head title="Sources" note="Each source is a plug-in. Add, test, pause or remove one while the app runs.">
        <button className={quiet} disabled={asked}
          onClick={() => act(async () => {
            await call("/ingest", "POST");
            setAsked(true);
          })}>
          {asked ? "Waiting for the worker" : "Collect news now"}
        </button>
        <button className={`${primary} gap-2`} onClick={() => setEditing("new")}>
          <Icon name="plus" size={16} />
          Add source
        </button>
      </Head>
      <Problem text={error} />
      {editing && (
        <Editor key={editing} source={edited} types={data.types} onDone={done}
          onCancel={() => setEditing(null)} />
      )}
      <div className="grid grid-cols-[repeat(auto-fit,minmax(165px,1fr))] gap-3">
        <Kpi label="Sources healthy" value={`${count("good")} / ${on.length}`} note={troubled || "All working"}
          tone={troubled ? "warn" : "good"} />
        <Kpi label="Reports, last 24 h" value={String(reports)}
          note={`from ${on.filter((s) => s.items_24h > 0).length} sources`} />
      </div>
      <div className="overflow-x-auto rounded-[18px] border border-line bg-surface">
        <table className="w-full min-w-[1000px] text-left text-sm [overflow-wrap:normal]">
          <thead className="bg-page/50 text-xs text-muted">
            <tr className="*:px-2 *:py-3 *:font-semibold *:whitespace-nowrap *:first:pl-5">
              <th>Source</th><th>Type</th><th>Lang</th><th>Every</th><th>Status</th>
              <th>Last read</th><th className="text-right">24 h</th><th>On</th><th />
            </tr>
          </thead>
          <tbody>
            {data.sources.map((s) => {
              const [tone, label, note] = state(s);
              return (
                <tr key={s.id} className="border-t border-line hover:bg-page/40 *:px-2 *:py-2 *:first:pl-5 *:last:pr-5">
                  <td>
                    <div className="flex items-center gap-2.5">
                      <OutletMark name={s.publisher} />
                      <div className="min-w-0">
                        <p className="font-bold">{s.name}</p>
                        <p className="max-w-56 truncate text-[13px] text-muted" title={s.url}>
                          {s.type === "telegram" ? `t.me/${s.url}` : s.url.replace(/^https?:\/\/(www\.)?/, "")}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td className="whitespace-nowrap">
                    <span className="topic text-xs" style={{ "--c": TYPE_COLORS[s.type] ?? "#6b5e50" } as React.CSSProperties}>
                      {data.types[s.type]}
                    </span>
                  </td>
                  <td className="font-semibold">{LANG[s.lang]}</td>
                  <td className="whitespace-nowrap">{s.fetch_minutes} min</td>
                  <td>
                    <Badge tone={tone}>{label}</Badge>
                    {note && <p className="mt-1 line-clamp-2 w-36 text-xs text-muted" title={note}>{note}</p>}
                  </td>
                  <td className="whitespace-nowrap">{s.last_ok_at ? timeAgo(s.last_ok_at, "en") : "Never"}</td>
                  <td className="text-right font-bold">{s.items_24h}</td>
                  <td>
                    <Switch on={s.enabled} label={`Read ${s.name}`}
                      onChange={(enabled) =>
                        act(() => call(`/sources/${s.id}`, "PUT", { ...toInput(s), enabled }))
                      } />
                  </td>
                  <td>
                    <div className="flex justify-end gap-2">
                      <button className={quiet} aria-label={`Edit or test ${s.name}`}
                        onClick={() => {
                          setEditing(s.id);
                          window.scrollTo({ top: 0 });
                        }}>
                        Edit
                      </button>
                      <button className={quiet} aria-label={`Remove ${s.name}`} onClick={() => remove(s)}>
                        Remove
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
