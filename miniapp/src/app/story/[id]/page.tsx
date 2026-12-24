"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { ApiError, getStory, type StoryDetail } from "@/lib/api";
import { timeAgo, TOPICS, useLanguage } from "@/lib/i18n";
import { openSource, telegram } from "@/lib/telegram";

export default function StoryPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { lang, t } = useLanguage();
  const [story, setStory] = useState<StoryDetail | null>(null);
  const [error, setError] = useState<"missing" | "failed" | null>(null);
  const [inTelegram, setInTelegram] = useState(false);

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

  return (
    <main>
      {!inTelegram && (
        <Link href="/" className="back">
          {t.back}
        </Link>
      )}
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
        <article>
          <p className="meta">
            {topic && <span>{topic}</span>}
            <time dateTime={story.updated_at}>{timeAgo(story.updated_at, lang)}</time>
          </p>
          <h1 className="headline">{story.headline}</h1>
          {summary ? (
            <>
              <p className="lead" lang={lang}>
                {summary}
              </p>
              <p className="checked">{t.checked}</p>
            </>
          ) : (
            <p className="checked">{t.noSummary}</p>
          )}
          <h2 className="section">{t.sources}</h2>
          <ul className="sources">
            {story.items.map((item) => (
              <li key={item.id}>
                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={(e) => {
                    if (openSource(item.url)) e.preventDefault();
                  }}
                >
                  <p className="meta">
                    <span>{item.source}</span>
                    <time dateTime={item.published_at}>{timeAgo(item.published_at, lang)}</time>
                  </p>
                  <p className="title">{item.title}</p>
                  {item.excerpt && <p className="excerpt">{item.excerpt}</p>}
                  <p className="read">{t.read}</p>
                </a>
              </li>
            ))}
          </ul>
        </article>
      )}
    </main>
  );
}
