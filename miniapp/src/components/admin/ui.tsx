"use client";

export const field = "min-h-11 w-full rounded-lg border border-line bg-surface px-3";
export const primary =
  "min-h-11 rounded-lg bg-button px-4 font-semibold text-on-button disabled:opacity-50";
export const quiet = "min-h-11 rounded-lg border border-line px-3 text-accent disabled:opacity-50";

export function Field(props: { label: string; help?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-semibold">{props.label}</span>
      {props.children}
      {props.help && <span className="mt-1 block text-sm text-muted">{props.help}</span>}
    </label>
  );
}

export function Problem({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p role="alert" className="rounded-lg border border-red-500/50 bg-red-500/10 px-3 py-2">
      {text}
    </p>
  );
}
