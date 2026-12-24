"use client";

import { useState } from "react";
import { call, problem, type Source, type SourceInput, useAdmin } from "@/lib/admin";
import { timeAgo } from "@/lib/i18n";
import { Field, field, primary, Problem, quiet } from "./ui";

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
      className="space-y-4 rounded-xl bg-surface p-4"
      onSubmit={(e) => {
        e.preventDefault();
        void run("save");
      }}
    >
      <h2 className="text-lg font-bold">
        {props.source ? `Edit ${props.source.name}` : "Add a source"}
      </h2>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name">
          <input className={field} required minLength={2} maxLength={60} value={form.name}
            onChange={(e) => set({ name: e.target.value })} />
        </Field>
        <Field label="Outlet" help="Feeds of one outlet share this name. Empty means same as the name.">
          <input className={field} maxLength={60} value={form.publisher}
            onChange={(e) => set({ publisher: e.target.value })} />
        </Field>
        <Field label="Type">
          <select className={field} value={form.type} onChange={(e) => set({ type: e.target.value })}>
            {Object.entries(props.types).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Main language">
          <select className={field} value={form.lang}
            onChange={(e) => set({ lang: e.target.value as SourceInput["lang"] })}>
            <option value="en">English</option>
            <option value="am">Amharic</option>
            <option value="mixed">Both</option>
          </select>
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
      <Field label="Check for news every (minutes)">
        <input className={field} type="number" min={5} max={1440} required value={form.fetch_minutes}
          onChange={(e) => set({ fetch_minutes: e.target.valueAsNumber || 0 })} />
      </Field>

      <Problem text={error} />
      {preview && (
        <div aria-live="polite">
          <p className="font-semibold">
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

function state(s: Source): string {
  if (!s.enabled) return "Paused";
  if (s.status === "error") return `Failing: ${s.last_error}`;
  if (s.status === "unknown") return "Not read yet";
  if (s.quiet) return `Works, but its newest report is from ${timeAgo(s.newest_item_at ?? "", "en")}`;
  return `Works, read ${timeAgo(s.last_ok_at ?? "", "en")}`;
}

export function Sources() {
  const { data, error, reload, setError } = useAdmin<{
    sources: Source[];
    types: Record<string, string>;
  }>("/sources");
  const [editing, setEditing] = useState<string | null>(null); // a source id, or "new"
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
    const text = `Remove ${s.name} and its ${s.item_count} reports? To keep them, pause it instead.`;
    if (confirm(text)) void act(() => call(`/sources/${s.id}`, "DELETE"));
  };

  return (
    <div className="space-y-3">
      <Problem text={error} />
      {editing === "new" ? (
        <Editor source={null} types={data.types} onDone={done} onCancel={() => setEditing(null)} />
      ) : (
        <button className={primary} onClick={() => setEditing("new")}>
          Add a source
        </button>
      )}
      {data.sources.map((s) =>
        editing === s.id ? (
          <Editor key={s.id} source={s} types={data.types} onDone={done}
            onCancel={() => setEditing(null)} />
        ) : (
          <div key={s.id} className="rounded-xl bg-surface p-4">
            <p className="text-lg font-bold">{s.name}</p>
            <p className="text-sm text-muted">
              {data.types[s.type]}, {s.url}
            </p>
            <p className={s.enabled && s.status === "error" ? "text-red-600 dark:text-red-400" : ""}>
              {state(s)}
            </p>
            <p className="text-sm text-muted">
              {s.item_count} reports, checked every {s.fetch_minutes} minutes
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button className={quiet} onClick={() => setEditing(s.id)}>
                Edit
              </button>
              <button className={quiet}
                onClick={() =>
                  act(() => call(`/sources/${s.id}`, "PUT", { ...toInput(s), enabled: !s.enabled }))
                }>
                {s.enabled ? "Pause" : "Resume"}
              </button>
              <button className={quiet} onClick={() => remove(s)}>
                Remove
              </button>
            </div>
          </div>
        ),
      )}
    </div>
  );
}
