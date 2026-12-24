"use client";

import Link from "next/link";
import type { Story } from "@/lib/api";
import { timeAgo, TOPIC_COLORS, TOPICS, useLanguage } from "@/lib/i18n";
import { OutletMark } from "./OutletMark";
import { SourceLink } from "./SourceLink";

/** `lead` is the label of the big first card, for example "Top story". */
export function StoryCard({ story, lead }: { story: Story; lead?: string }) {
  const { lang, t } = useLanguage();
  const summary = lang === "am" ? story.summary_am : story.summary_en;
  const title = (lang === "am" ? story.title_am : story.title_en) ?? story.headline;
  const topic = story.topic ? TOPICS[story.topic]?.[lang] : null;
  const label = lead ?? topic;
  const color = { "--c": TOPIC_COLORS[story.topic ?? "other"] } as React.CSSProperties;
  return (
    <article className={lead ? "card lead-card" : "card"}>
      <p className="meta">
        {label && <span className="topic" style={lead ? undefined : color}>{label}</span>}
        <time dateTime={story.updated_at}>{timeAgo(story.updated_at, lang)}</time>
        <b className="pill font-semibold" aria-label={story.langs.map((l) => t.language[l as "am" | "en"]).join(", ")}>
          {story.langs.map((l) => (l === "am" ? "አማ" : "EN")).join(" · ")}
        </b>
      </p>
      <h2>
        <Link href={`/story/${story.id}`}>{title}</Link>
      </h2>
      {summary && <p className="summary">{summary}</p>}
      {story.sources.length > 1 && (
        <p className="mt-3 text-sm font-semibold text-(--accent)">{t.outlets(story.sources.length)}</p>
      )}
      <div className="chips">
        {story.sources.map((s) => (
          <SourceLink key={s.publisher} url={s.url}>
            <OutletMark name={s.publisher} />
            {s.publisher}
          </SourceLink>
        ))}
      </div>
    </article>
  );
}
