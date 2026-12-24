"use client";

import { useEffect, useRef } from "react";
import { useLanguage } from "@/lib/i18n";
import { Icon } from "./Icon";

type Props = {
  title: string;
  gold?: string; // the same title in Amharic, next to an English one
  note?: string;
  icon?: React.ReactNode;
  hero?: React.ReactNode; // more on the green, which scrolls away with the content
  footer?: React.ReactNode; // stays visible while the content scrolls
  onClose: () => void;
  children: React.ReactNode;
};

/** A panel from the bottom of the screen. The browser handles focus and the Escape key. */
export function Sheet({ title, gold, note, icon, hero, footer, onClose, children }: Props) {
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
      className={`fixed inset-x-0 top-auto bottom-0 mx-auto w-full max-w-[640px] flex-col overflow-hidden rounded-t-[26px] bg-page text-ink backdrop:bg-black/50 open:flex ${footer ? "h-[88dvh] max-h-none" : "max-h-[88dvh]"}`}
    >
      <header className="hero relative z-1 -mb-px flex-none">
        <div className="pt-2! pr-3! pb-3.5! pl-5!">
          <span className="mx-auto mb-1.5 block h-[5px] w-10 rounded-full bg-white/30" aria-hidden="true" />
          <div className="flex items-center gap-3">
            {icon && <span className="brand size-10!">{icon}</span>}
            <div className="min-w-0 flex-1">
              <h2 className="text-xl leading-tight font-extrabold">
                {title} {gold && <span lang="am" className="text-base font-bold text-gold">{gold}</span>}
              </h2>
              {note && <p className="mt-0.5 text-[13px] leading-snug text-mist">{note}</p>}
            </div>
            <button
              className="flex size-11 flex-none items-center justify-center rounded-full bg-white/12"
              aria-label={t.close}
              onClick={() => ref.current?.close()}
            >
              <Icon name="close" size={18} />
            </button>
          </div>
        </div>
      </header>
      {!hero && <div className="tibeb thin flex-none" />}
      <div className="flex-1 overflow-y-auto">
        {hero && (
          <>
            <div className="hero"><div className="pt-1! pb-5!">{hero}</div></div>
            <div className="tibeb" />
          </>
        )}
        <div className="p-4">{children}</div>
      </div>
      {footer && (
        <div className="border-t border-line bg-surface px-4 pt-3 pb-[calc(16px+env(safe-area-inset-bottom))]">
          {footer}
        </div>
      )}
    </dialog>
  );
}
