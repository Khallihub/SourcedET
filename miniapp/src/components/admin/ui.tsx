"use client";

export { Switch } from "../Switch";

export const field =
  "min-h-11 w-full rounded-[10px] border border-line bg-surface px-3 text-[15px]";
export const primary =
  "inline-flex min-h-11 items-center justify-center rounded-[11px] bg-button px-4 text-sm font-bold text-on-button disabled:opacity-50";
export const quiet =
  "inline-flex min-h-11 flex-none items-center justify-center rounded-[11px] border border-line bg-surface px-3.5 text-sm font-semibold disabled:opacity-50";
export const card = "rounded-[18px] border border-line bg-surface p-5";
export const pick =
  "min-h-11 rounded-full border border-line bg-surface px-4 text-[13px] font-semibold aria-pressed:border-button aria-pressed:bg-button aria-pressed:text-on-button";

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
        <h1 className="text-[30px] leading-tight font-extrabold tracking-tight">{props.title}</h1>
        <p className="mt-1 text-sm text-muted">{props.note}</p>
      </div>
      <div className="flex flex-wrap gap-2.5">{props.children}</div>
    </header>
  );
}

const TONES = {
  good: "bg-soft text-accent",
  warn: "bg-note text-on-note",
  bad: "bg-red-500/12 text-[#b42318] dark:text-red-300",
  off: "bg-page text-muted",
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

export function Kpi(props: { label: string; value: string; note: string; tone?: "good" | "warn" }) {
  const color = { good: "text-accent", warn: "text-on-note" };
  return (
    <div className="rounded-2xl border border-line bg-surface px-4.5 py-4">
      <p className="text-xs font-semibold text-muted">{props.label}</p>
      <p className="mt-1.5 font-display text-[28px] leading-tight font-extrabold tracking-tight">{props.value}</p>
      <p className={`mt-0.5 text-xs font-semibold ${props.tone ? color[props.tone] : "text-muted"}`}>
        {props.note}
      </p>
    </div>
  );
}
