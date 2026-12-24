"use client";

import Link from "next/link";
import type { Story } from "@/lib/api";
import { timeAgo, TOPIC_COLORS, TOPICS, useLanguage } from "@/lib/i18n";
import { OutletMark } from "./OutletMark";
import { Photo } from "./Photo";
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
      {lead && story.image && (
        <Photo url={story.image.url} className="-mx-5 -mt-5 mb-4 h-48 w-[calc(100%+40px)] max-w-none rounded-t-[21px] object-cover object-[50%_20%]" />
      )}
      <p className="meta">
        {label && <span className="topic" style={lead ? undefined : color}>{label}</span>}
        <time dateTime={story.updated_at}>{timeAgo(story.updated_at, lang)}</time>
        <b className="pill font-semibold" aria-label={story.langs.map((l) => t.language[l as "am" | "en"]).join(", ")}>
          {story.langs.map((l) => (l === "am" ? "አማ" : "EN")).join(" · ")}
        </b>
      </p>
      <div className="flex items-start gap-3">
        <h2 className="min-w-0 flex-1">
          <Link href={`/story/${story.id}`}>{title}</Link>
        </h2>
        {!lead && story.image && <Photo url={story.image.url} className="size-[84px] flex-none rounded-xl object-cover object-[50%_20%]" />}
      </div>
      {summary && <p className="summary">{summary}</p>}
      {(story.reports > 1 || story.has_views) && (
        <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm font-semibold text-(--accent)">
          {story.sources.length > 1 ? (
            <span>{t.outlets(story.sources.length)}</span>
          ) : (
            story.reports > 1 && <span>{t.reports(story.reports)}</span>
          )}
          {story.has_views && <span className="pill">{t.views}</span>}
        </p>
      )}
      {story.image && (
        <p className="mt-2 text-xs text-(--muted)">{t.photo(story.image.source)}</p>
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
