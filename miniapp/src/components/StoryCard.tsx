"use client";

import Link from "next/link";
import type { Story } from "@/lib/api";
import { timeAgo, TOPICS, useLanguage } from "@/lib/i18n";
import { SourceLink } from "./SourceLink";

export function StoryCard({ story }: { story: Story }) {
  const { lang, t } = useLanguage();
  const summary = lang === "am" ? story.summary_am : story.summary_en;
  const title = (lang === "am" ? story.title_am : story.title_en) ?? story.headline;
  const topic = story.topic ? TOPICS[story.topic]?.[lang] : null;
  const reported = story.langs.length > 1 ? "mixed" : (story.langs[0] as "am" | "en" | "mixed");
  return (
    <article className="card">
      <p className="meta">
        {topic && <span>{topic}</span>}
        <time dateTime={story.updated_at}>{timeAgo(story.updated_at, lang)}</time>
        <b className="pill font-normal">{t.language[reported]}</b>
      </p>
      <h2>
        <Link href={`/story/${story.id}`}>{title}</Link>
      </h2>
      {summary && <p className="summary">{summary}</p>}
      {story.sources.length > 1 && (
        <p className="mt-2.5 text-sm font-semibold text-accent">
          {t.outlets(story.sources.length)}
        </p>
      )}
      <div className="chips">
        {story.sources.map((s) => (
          <SourceLink key={s.publisher} url={s.url}>
            {s.publisher}
          </SourceLink>
        ))}
      </div>
    </article>
  );
}
