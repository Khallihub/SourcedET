"use client";

import Link from "next/link";
import type { Story } from "@/lib/api";
import { timeAgo, TOPIC_COLORS, TOPICS, useLanguage } from "@/lib/i18n";
import { Icon } from "./Icon";
import { OutletMark } from "./OutletMark";
import { Photo } from "./Photo";
import { SourceLink } from "./SourceLink";

/** `lead` is the label of the big first card, for example "Top story". */
export function StoryCard({ story, lead }: { story: Story; lead?: string }) {
  const { lang, t } = useLanguage();
  const summary = lang === "am" ? story.summary_am : story.summary_en;
  const title = (lang === "am" ? story.title_am : story.title_en) ?? story.headline;
  const topic = story.topic ? TOPICS[story.topic]?.[lang] : null;
  const color = { "--c": TOPIC_COLORS[story.topic ?? "other"] } as React.CSSProperties;
  return (
    <article className={lead ? "card lead-card" : "card"}>
      {lead && story.image && (
        <div className="-mx-5 -mt-[18px] mb-4 overflow-hidden rounded-t-[21px]">
          <Photo url={story.image.url} className="aspect-video w-full bg-leaf object-cover object-[50%_20%]" />
          <div className="tibeb thin" />
        </div>
      )}
      <p className="meta">
        {lead ? (
          <span className="label">{lead}</span>
        ) : (
          topic && <span className="topic" style={color}>{topic}</span>
        )}
        {story.has_views && <span className="pill">{t.views}</span>}
        <time dateTime={story.updated_at}>{timeAgo(story.updated_at, lang)}</time>
      </p>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <h2>
            <Link href={`/story/${story.id}`}>{title}</Link>
          </h2>
          <p className="summary">{summary ?? t.noSummary}</p>
        </div>
        {!lead && story.image && (
          <Photo url={story.image.url} className="size-24 flex-none rounded-[14px] bg-page object-cover object-[50%_20%]" />
        )}
      </div>
      {story.image && <p className="mt-2 text-xs text-(--muted)">{t.photo(story.image.source)}</p>}
      <Outlets story={story} />
    </article>
  );
}

/** One outlet is a link to its report. Several open into a list of links. */
function Outlets({ story }: { story: Story }) {
  const { t } = useLanguage();
  const [only, ...others] = story.sources;
  const langs = (
    <b className="pill ml-auto" aria-label={story.langs.map((l) => t.language[l as "am" | "en"]).join(", ")}>
      {story.langs.map((l) => (l === "am" ? "አማ" : "EN")).join(" · ")}
    </b>
  );
  if (!only) return null;
  if (others.length === 0)
    return (
      <div className="outlets">
        <SourceLink url={only.url}>
          <OutletMark name={only.publisher} />
          <span className="min-w-0">
            {t.readOn(only.publisher)}
            {story.reports > 1 && ` · ${t.reports(story.reports)}`}
          </span>
          <Icon name="out" size={15} />
          {langs}
        </SourceLink>
      </div>
    );
  return (
    <details className="outlets">
      <summary>
        <span className="stack">
          {story.sources.slice(0, 4).map((s) => <OutletMark key={s.publisher} name={s.publisher} />)}
        </span>
        {t.outlets(story.sources.length)}
        <span className="turn"><Icon name="next" size={15} /></span>
        {langs}
      </summary>
      <div className="chips">
        {story.sources.map((s) => (
          <SourceLink key={s.publisher} url={s.url}>
            <OutletMark name={s.publisher} />
            {s.publisher}
          </SourceLink>
        ))}
      </div>
    </details>
  );
}
