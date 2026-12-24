"use client";

import { useEffect, useRef } from "react";
import { useLanguage } from "@/lib/i18n";

/** A panel from the bottom of the screen. The browser handles focus and the Escape key. */
export function Sheet(props: { title: string; onClose: () => void; children: React.ReactNode }) {
  const { t } = useLanguage();
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onClose={props.onClose}
      onClick={(e) => {
        if (e.target === ref.current) ref.current?.close(); // a tap outside the panel
      }}
      aria-label={props.title}
      className="fixed inset-x-0 top-auto bottom-0 mx-auto max-h-[85dvh] w-full max-w-[640px] overflow-y-auto rounded-t-2xl bg-page text-ink backdrop:bg-black/50"
    >
      <div className="p-4 pb-[calc(24px+env(safe-area-inset-bottom))]">
        <div className="mb-2 flex items-center justify-between gap-4">
          <h2 className="text-xl font-bold">{props.title}</h2>
          <button className="min-h-11 text-accent" onClick={() => ref.current?.close()}>
            {t.close}
          </button>
        </div>
        {props.children}
      </div>
    </dialog>
  );
}
