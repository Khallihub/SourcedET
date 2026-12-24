"use client";

import type { View } from "@/lib/api";
import { timeAgo, useLanguage } from "@/lib/i18n";
import { SourceLink } from "./SourceLink";

const STANCES = [
  { key: "supports", color: "#0b7a5e" },
  { key: "opposes", color: "#b45309" },
  { key: "mixed", color: "#475569" },
] as const;

/** The positions reported on a disputed story, side by side, each with the report it comes from. */
export function Views({ views }: { views: View[] }) {
  const { lang, t } = useLanguage();
  if (views.length === 0) return null;
  return (
    <section aria-labelledby="views">
      <h2 className="section" id="views">{t.views}</h2>
      <p className="mb-3 text-sm text-muted">{t.viewsNote}</p>
      {STANCES.map(({ key, color }) => {
        const side = views.filter((v) => v.stance === key);
        if (side.length === 0) return null;
        return (
          <div key={key} className="mb-3 overflow-hidden rounded-[18px] bg-surface">
            <h3 className="px-4 py-2 text-sm font-bold text-white" style={{ background: color }}>
              {t.stance[key]}
            </h3>
            <ul className="list-none divide-y divide-line p-0">
              {side.map((v) => (
                <li key={v.url + v.holder_en} className="px-4 py-3">
                  <p className="text-[13px] font-semibold text-muted">{t.group[v.holder_group]}</p>
                  <p className="font-bold">{lang === "am" ? v.holder_am : v.holder_en}</p>
                  <p className="mt-1">{lang === "am" ? v.view_am : v.view_en}</p>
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
