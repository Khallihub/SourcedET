"use client";

import { TOPICS, useLanguage } from "@/lib/i18n";
import { Sheet } from "./Sheet";

export function TopicSheet({ shown, onClose }: { shown: string[]; onClose: () => void }) {
  const { lang, topics, setTopics, t } = useLanguage();
  return (
    <Sheet title={t.choose} onClose={onClose}>
      <div className="rounded-[18px] border border-line bg-surface">
        {shown.map((key) => (
          <label
            key={key}
            className="flex min-h-12 items-center gap-3 border-line px-4 not-first:border-t"
          >
            <input
              type="checkbox"
              className="size-5 accent-(--switch)"
              checked={topics.includes(key)}
              onChange={(e) =>
                setTopics(e.target.checked ? [...topics, key] : topics.filter((x) => x !== key))
              }
            />
            {TOPICS[key]?.[lang]}
          </label>
        ))}
      </div>
    </Sheet>
  );
}
