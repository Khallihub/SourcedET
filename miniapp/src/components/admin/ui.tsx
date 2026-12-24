"use client";

export const field =
  "min-h-11 w-full rounded-[10px] border border-line bg-surface px-3 text-[15px]";
export const primary =
  "inline-flex min-h-11 items-center justify-center rounded-[11px] bg-button px-4 text-sm font-bold text-on-button disabled:opacity-50";
export const quiet =
  "inline-flex min-h-11 flex-none items-center justify-center rounded-[11px] border border-line bg-surface px-3.5 text-sm font-semibold disabled:opacity-50";
export const card = "rounded-[18px] bg-surface p-5";

export function Field(props: { label: string; help?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-[13px] font-semibold">{props.label}</span>
      {props.children}
      {props.help && <span className="mt-1 block text-[13px] text-muted">{props.help}</span>}
    </label>
  );
}

export function Problem({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p role="alert" className="rounded-xl border border-red-500/50 bg-red-500/10 px-3.5 py-2.5">
      {text}
    </p>
  );
}

/** The title row of a section, with its main buttons on the right. */
export function Head(props: { title: string; note: string; children?: React.ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[26px] leading-tight font-extrabold tracking-tight">{props.title}</h1>
        <p className="mt-1 text-sm text-muted">{props.note}</p>
      </div>
      <div className="flex flex-wrap gap-2.5">{props.children}</div>
    </header>
  );
}

const TONES = {
  good: "bg-emerald-500/15 text-emerald-800 dark:text-emerald-300",
  warn: "bg-amber-500/20 text-amber-900 dark:text-amber-200",
  bad: "bg-red-500/15 text-red-800 dark:text-red-300",
  off: "bg-slate-500/15 text-muted",
};
export type Tone = keyof typeof TONES;

export function Badge({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-bold whitespace-nowrap ${TONES[tone]}`}>
      <span className="size-1.5 rounded-full bg-current" />
      {children}
    </span>
  );
}

export function Switch(props: { on: boolean; label: string; onChange: (on: boolean) => void; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={props.on} aria-label={props.label}
      disabled={props.disabled} onClick={() => props.onChange(!props.on)}
      className="flex min-h-11 flex-none items-center disabled:opacity-50">
      <span className={`flex h-[26px] w-11 rounded-full p-[3px] ${props.on ? "justify-end bg-button" : "bg-slate-400"}`}>
        <span className="size-5 rounded-full bg-white shadow" />
      </span>
    </button>
  );
}

export function Kpi(props: { label: string; value: string; note: string; tone?: "good" | "warn" }) {
  const color = { good: "text-accent", warn: "text-amber-800 dark:text-amber-300" };
  return (
    <div className="rounded-2xl bg-surface px-4.5 py-4">
      <p className="text-[13px] font-semibold text-muted">{props.label}</p>
      <p className="mt-1 text-[26px] leading-tight font-extrabold tracking-tight">{props.value}</p>
      <p className={`mt-0.5 text-[13px] font-semibold ${props.tone ? color[props.tone] : "text-muted"}`}>
        {props.note}
      </p>
    </div>
  );
}
