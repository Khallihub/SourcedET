"use client";

import type { SourceItem, StoryDetail } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { OutletMark } from "./OutletMark";
import { SourceLink } from "./SourceLink";

/** One line per outlet on what its report leads with, so the angles can be compared. */
export function Coverage({ lines, items }: { lines: StoryDetail["coverage"]; items: SourceItem[] }) {
  const { lang, t } = useLanguage();
  const told = lines.flatMap((line) => {
    const item = items.find((i) => i.id === line.item_id);
    return item ? [{ item, text: lang === "am" ? line.am : line.en }] : [];
  });
  if (told.length < 2) return null;
  return (
    <section aria-labelledby="coverage">
      <h2 className="section" id="coverage">{t.coverage}</h2>
      <p className="mx-1 -mt-1 mb-3 text-[13px] text-muted">{t.coverageNote}</p>
      <ul className="list-none divide-y divide-line overflow-hidden rounded-[18px] border border-line bg-surface p-0">
        {told.map(({ item, text }) => (
          <li key={item.id} className="flex items-start gap-3 px-4 py-3">
            <OutletMark name={item.source} />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-bold">{item.source}</p>
              <p className="mt-0.5 text-[15px]">{text}</p>
              <p className="view-source">
                <SourceLink url={item.url}>{t.readOn(item.source)} ↗</SourceLink>
              </p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}
