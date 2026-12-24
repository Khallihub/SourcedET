"use client";

import Link from "next/link";
import type { Story } from "@/lib/api";
import { timeAgo, TOPICS, useLanguage } from "@/lib/i18n";

export function StoryCard({ story }: { story: Story }) {
  const { lang, t } = useLanguage();
  const summary = lang === "am" ? story.summary_am : story.summary_en;
  const topic = story.topic ? TOPICS[story.topic]?.[lang] : null;
  return (
    <Link href={`/story/${story.id}`} className="card">
      <p className="meta">
        {topic && <span>{topic}</span>}
        <time dateTime={story.updated_at}>{timeAgo(story.updated_at, lang)}</time>
      </p>
      <h2>{story.headline}</h2>
      {summary && (
        <p className="summary" lang={lang}>
          {summary}
        </p>
      )}
      <p className={story.source_count > 1 ? "coverage many" : "coverage"}>
        {story.source_count > 1 && <strong>{t.outlets(story.source_count)}</strong>}
        <span>{story.source_names.join(", ")}</span>
      </p>
    </Link>
  );
}
