import { Icon } from "./Icon";

/** Something went wrong ("error"), or there is nothing to show ("empty"), with one way on. */
export function Notice(props: { kind: "error" | "empty"; text: string; action?: string; onAction?: () => void }) {
  const button = props.action && (
    <button onClick={props.onAction}
      className={`min-h-11 flex-none rounded-xl px-4 text-sm font-bold ${props.kind === "error" ? "bg-button text-on-button" : "mt-3 border border-line"}`}>
      {props.action}
    </button>
  );
  if (props.kind === "empty")
    return (
      <div className="flex flex-col items-center rounded-[18px] border border-line bg-surface px-4 py-5 text-center">
        <span className="text-muted"><Icon name="paper" size={30} /></span>
        <p className="mt-1.5 text-[15px] font-bold">{props.text}</p>
        {button}
      </div>
    );
  return (
    <div role="alert" className="flex items-center gap-3.5 rounded-[18px] border border-line bg-surface px-4 py-4.5">
      <span className="flex size-11 flex-none items-center justify-center rounded-[14px] bg-red-500/12 text-red-700 dark:text-red-300">
        <Icon name="offline" size={22} />
      </span>
      <p className="min-w-0 flex-1 text-[15px] leading-snug font-bold">{props.text}</p>
      {button}
    </div>
  );
}
