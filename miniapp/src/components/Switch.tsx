"use client";

export function Switch(props: { on: boolean; label: string; onChange: (on: boolean) => void; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={props.on} aria-label={props.label}
      disabled={props.disabled} onClick={() => props.onChange(!props.on)}
      className="flex min-h-11 flex-none items-center disabled:opacity-50">
      <span className={`flex h-[26px] w-11 rounded-full p-[3px] ${props.on ? "justify-end bg-(--switch)" : "bg-[#a89a86]"}`}>
        <span className="size-5 rounded-full bg-white shadow" />
      </span>
    </button>
  );
}
