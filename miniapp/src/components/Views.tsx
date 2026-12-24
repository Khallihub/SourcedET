"use client";

import type { View } from "@/lib/api";
import { timeAgo, useLanguage } from "@/lib/i18n";
import { SourceLink } from "./SourceLink";

const STANCES = [
  { key: "supports", color: "#0b6b3e" },
  { key: "opposes", color: "#a3540a" },
  { key: "mixed", color: "#1f4e79" },
] as const;

/** The positions reported on a disputed story, side by side, each with the report it comes from. */
export function Views({ views }: { views: View[] }) {
  const { lang, t } = useLanguage();
  if (views.length === 0) return null;
  return (
    <section aria-labelledby="views">
      <h2 className="section" id="views">{t.views}</h2>
      <p className="mx-1 -mt-1 mb-3 text-[13px] text-muted">{t.viewsNote}</p>
      {STANCES.map(({ key, color }) => {
        const side = views.filter((v) => v.stance === key);
        if (side.length === 0) return null;
        return (
          <div key={key} className="mb-3 overflow-hidden rounded-[18px] border border-line bg-surface">
            <h3 className="topic flex items-center gap-2 rounded-none! px-4! py-2.5! text-sm font-extrabold!"
              style={{ "--c": color } as React.CSSProperties}>
              <span className="size-2 rounded-full bg-current" />
              {t.stance[key]}
            </h3>
            <ul className="list-none divide-y divide-line p-0">
              {side.map((v) => (
                <li key={v.url + v.holder_en} className="px-4 pt-3 pb-1">
                  <p className="text-xs font-semibold text-muted">{t.group[v.holder_group]}</p>
                  <p className="text-[15px] font-bold">{lang === "am" ? v.holder_am : v.holder_en}</p>
                  <p className="mt-1 text-[15px]">{lang === "am" ? v.view_am : v.view_en}</p>
                  <p className="view-source">
                    <SourceLink url={v.url}>
                      {v.publisher} ({t.kind[v.kind]}) ↗
                    </SourceLink>
                    <span className="text-muted"> · {timeAgo(v.published_at, lang)}</span>
                  </p>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </section>
  );
}
