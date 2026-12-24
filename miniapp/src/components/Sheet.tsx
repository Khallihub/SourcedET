"use client";

import { useEffect, useRef } from "react";
import { useLanguage } from "@/lib/i18n";
import { Icon } from "./Icon";

type Props = {
  title: string;
  note?: string;
  footer?: React.ReactNode; // stays visible while the content scrolls
  onClose: () => void;
  children: React.ReactNode;
};

/** A panel from the bottom of the screen. The browser handles focus and the Escape key. */
export function Sheet({ title, note, footer, onClose, children }: Props) {
  const { t } = useLanguage();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) ref.current?.close(); // a tap outside the panel
      }}
      aria-label={title}
      className={`fixed inset-x-0 top-auto bottom-0 mx-auto w-full max-w-[640px] flex-col overflow-hidden rounded-t-[26px] bg-page text-ink backdrop:bg-black/50 open:flex ${footer ? "h-[88dvh] max-h-none" : "max-h-[85dvh]"}`}
    >
      <header className="flex items-start justify-between gap-4 border-b border-line py-3 pr-3 pl-5">
        <div>
          <h2 className="text-xl font-extrabold">{title}</h2>
          {note && <p className="text-[13px] text-muted">{note}</p>}
        </div>
        <button
          className="flex size-11 flex-none items-center justify-center rounded-full bg-surface"
          aria-label={t.close}
          onClick={() => ref.current?.close()}
        >
          <Icon name="close" size={18} />
        </button>
      </header>
      <div className="flex-1 overflow-y-auto p-4">{children}</div>
      {footer && (
        <div className="border-t border-line bg-surface px-4 pt-3 pb-[calc(16px+env(safe-area-inset-bottom))]">
          {footer}
        </div>
      )}
    </dialog>
  );
}
