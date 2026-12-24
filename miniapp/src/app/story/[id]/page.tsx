"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AskSheet } from "@/components/AskSheet";
import { Cited } from "@/components/Cited";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { Icon } from "@/components/Icon";
import { OutletMark } from "@/components/OutletMark";
import { Photo } from "@/components/Photo";
import { SourceLink } from "@/components/SourceLink";
import { Views } from "@/components/Views";
import { ApiError, getConfig, getStory, type StoryDetail } from "@/lib/api";
import { timeAgo, timeSpan, TOPIC_COLORS, TOPICS, useLanguage } from "@/lib/i18n";
import { shareStory, telegram } from "@/lib/telegram";

export default function StoryPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { lang, t } = useLanguage();
  const [story, setStory] = useState<StoryDetail | null>(null);
  const [error, setError] = useState<"missing" | "failed" | null>(null);
  const [inTelegram, setInTelegram] = useState(false);
  const [canAsk, setCanAsk] = useState(true);
  const [asking, setAsking] = useState(false);
  const [copied, setCopied] = useState(false);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setError(null);
      try {
        setStory(await getStory(id, signal));
      } catch (e) {
        if (signal?.aborted) return;
        const missing = e instanceof ApiError && [404, 422].includes(e.status);
        setError(missing ? "missing" : "failed");
      }
    },
    [id],
  );

  useEffect(() => {
    const request = new AbortController();
    void load(request.signal);
    return () => request.abort();
  }, [load]);

  useEffect(() => {
    getConfig()
      .then((config) => setCanAsk(config.ask_enabled))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const app = telegram();
    if (!app) return;
    setInTelegram(true);
    app.ready();
    const back = () => router.push("/");
    app.BackButton.onClick(back);
    app.BackButton.show();
    return () => {
      app.BackButton.offClick(back);
      app.BackButton.hide();
    };
  }, [router]);

  const summary = story && (lang === "am" ? story.summary_am : story.summary_en);
  const topic = story?.topic ? TOPICS[story.topic]?.[lang] : null;
  const color = { "--c": TOPIC_COLORS[story?.topic ?? "other"] } as React.CSSProperties;
  const title = story && ((lang === "am" ? story.title_am : story.title_en) ?? story.headline);
  const otherTitle = story && (lang === "am" ? story.title_en : story.title_am);
  const differs = story && (lang === "am" ? story.differs_am : story.differs_en);
  // Reports of one outlet stand together, so its interviews on one issue read as one source.
  const order = [...new Set((story?.items ?? []).map((i) => i.source))];
  const items = [...(story?.items ?? [])].sort((a, b) => order.indexOf(a.source) - order.indexOf(b.source));
  const outlets = new Set(items.map((i) => i.source)).size;
  const langs = [...new Set(items.map((i) => i.lang))];
  const pictured = items.find((i) => i.image_url);
  const cited = { ids: items.map((i) => i.id), anchor: (n: number) => `#report-${n}` };

  return (
    <main>
      <div className="flex min-h-11 items-center justify-between">
        {inTelegram ? (
          <span />
        ) : (
          <Link href="/" className="back">
            {t.back}
          </Link>
        )}
        {story && title && (
          <span className="flex items-center gap-1 text-sm text-muted">
            <span role="status">{copied && t.copied}</span>
            <button
              className="flex size-11 items-center justify-center text-ink"
              aria-label={t.share}
              onClick={() =>
                shareStory(story.id, title)
                  .then((how) => setCopied(how === "copied"))
                  .catch(() => {}) // the reader closed the share menu
              }
            >
              <Icon name="share" />
            </button>
          </span>
        )}
      </div>
      {error && (
        <div className="notice" role="alert">
          <p>{t[error]}</p>
          {error === "failed" && <button onClick={() => load()}>{t.retry}</button>}
        </div>
      )}
      {!story && !error && (
        <div className="skeletons">
          <span className="sr">{t.loading}</span>
          <div className="skeleton" />
        </div>
      )}
      {story && (
        <ErrorBoundary onRetry={() => void load()}>
          <article>
            <p className="meta">
              {topic && <span className="topic" style={color}>{topic}</span>}
              <time dateTime={story.updated_at}>{timeAgo(story.updated_at, lang)}</time>
            </p>
            <h1 className="headline">{title}</h1>
            {otherTitle && (
              <p className="mt-2 text-[15px] text-muted" lang={lang === "am" ? "en" : "am"}>
                {otherTitle}
              </p>
            )}
            {pictured?.image_url && (
              <figure className="mt-4">
                <Photo url={pictured.image_url} className="max-h-[420px] w-full rounded-[18px] bg-surface object-contain" />
                <figcaption className="mt-1 text-xs text-muted">{t.photo(pictured.source)}</figcaption>
              </figure>
            )}
            {outlets > 1 && (
              <dl className="mt-4 grid grid-cols-3 gap-2 *:flex *:flex-col-reverse *:justify-end *:rounded-[14px] *:bg-surface *:px-3 *:py-2.5 [&_dd]:text-lg [&_dd]:font-extrabold [&_dt]:text-xs [&_dt]:text-muted">
                <div><dt>{t.outletCount}</dt><dd>{outlets}</dd></div>
                <div>
                  <dt>{t.languages}</dt>
                  <dd>{langs.map((l) => (l === "am" ? "አማ" : "EN")).join(" · ")}</dd>
                </div>
                <div><dt>{t.span}</dt><dd>{timeSpan(items.map((i) => i.published_at), lang)}</dd></div>
              </dl>
            )}
            {summary ? (
              <section className="mt-3.5 rounded-[20px] bg-surface p-4" lang={lang}>
                <p className="flex items-center gap-2 text-[13px] font-bold text-accent">
                  <Icon name="check" size={18} />
                  {t.checked}
                </p>
                <p className="lead">
                  <Cited text={summary} {...cited} />
                </p>
                {differs && (
                  <div className="mt-3.5 rounded-[14px] bg-note px-3.5 py-3 text-sm text-on-note [--accent:var(--on-note)]">
                    <h2 className="mb-1 font-bold">{t.differs}</h2>
                    <p><Cited text={differs} {...cited} /></p>
                  </div>
                )}
              </section>
            ) : (
              <p className="checked">{t.noSummary}</p>
            )}
            <Views views={story.views} />
            <h2 className="section">{t.sources}</h2>
            <ul className="sources">
              {items.map((item, i) => (
                <li key={item.id} id={`report-${item.id}`} className={items[i - 1]?.source === item.source ? "more" : undefined}>
                  <SourceLink url={item.url}>
                    <div className="mb-2 flex items-center gap-2.5">
                      <OutletMark name={item.source} />
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-bold">
                          {item.source} <span className="num">{i + 1}</span>
                        </p>
                        <p className="text-[13px] text-muted">
                          {t.via[item.via] ?? item.via} ·{" "}
                          <time dateTime={item.published_at}>{timeAgo(item.published_at, lang)}</time>
                        </p>
                      </div>
                      <span className="pill text-xs font-bold">{item.lang === "am" ? "አማ" : "EN"}</span>
                    </div>
                    <p className="title">{item.title}</p>
                    {item.excerpt && <p className="excerpt">{item.excerpt}</p>}
                    {item.stale && <p className="excerpt">{t.staleItem}</p>}
                    <p className="read">{t.readOn(item.source)} ↗</p>
                  </SourceLink>
                </li>
              ))}
            </ul>
          </article>
        </ErrorBoundary>
      )}
      {story && canAsk && (
        <div className="fixed inset-x-0 bottom-0 border-t border-line bg-surface px-4 pt-3 pb-[calc(16px+env(safe-area-inset-bottom))]">
          <button className="mx-auto flex min-h-13 w-full max-w-[608px] items-center justify-center gap-2.5 rounded-2xl bg-button text-[15px] font-bold text-on-button"
            onClick={() => setAsking(true)}>
            <Icon name="ask" />
            {t.askStory}
          </button>
        </div>
      )}
      {story && asking && (
        <ErrorBoundary onRetry={() => setAsking(false)}>
          <AskSheet
            storyId={story.id}
            suggestions={[...t.storyQuestions, ...(outlets > 1 ? [t.differQuestion] : [])].map(
              (question) => ({ question }),
            )}
            onClose={() => setAsking(false)}
          />
        </ErrorBoundary>
      )}
    </main>
  );
}
