"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { StoryCard } from "@/components/StoryCard";
import { getStories, type Story } from "@/lib/api";
import { TOPICS, useLanguage } from "@/lib/i18n";
import { telegram } from "@/lib/telegram";

export default function Feed() {
  const { lang, setLang, t } = useLanguage();
  const [topic, setTopic] = useState<string | null>(null);
  const [stories, setStories] = useState<Story[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const request = useRef<AbortController | null>(null);

  const load = useCallback(async (forTopic: string | null, from: string | null) => {
    request.current?.abort(); // a quick second tap must not show the first topic's answer
    const current = new AbortController();
    request.current = current;
    setState("loading");
    if (!from) setStories([]);
    try {
      const page = await getStories(forTopic, from, current.signal);
      if (current.signal.aborted) return;
      setStories((old) => {
        const known = new Set(old.map((s) => s.id));
        return [...old, ...page.stories.filter((s) => !known.has(s.id))];
      });
      setCursor(page.next_cursor);
      setState("ready");
    } catch {
      if (!current.signal.aborted) setState("failed");
    }
  }, []);

  useEffect(() => {
    telegram()?.ready();
    telegram()?.expand();
  }, []);
  useEffect(() => {
    setCursor(null);
    void load(topic, null);
    return () => request.current?.abort();
  }, [topic, load]);

  return (
    <main>
      <header className="top">
        <div>
          <h1>ዜና</h1>
          <p>{t.tagline}</p>
        </div>
        <button
          className="lang"
          lang={lang === "am" ? "en" : "am"}
          onClick={() => setLang(lang === "am" ? "en" : "am")}
        >
          {lang === "am" ? "English" : "አማርኛ"}
        </button>
      </header>

      <nav className="topics" aria-label={t.all}>
        <button aria-pressed={!topic} onClick={() => setTopic(null)}>
          {t.all}
        </button>
        {Object.entries(TOPICS).map(([key, name]) => (
          <button key={key} aria-pressed={topic === key} onClick={() => setTopic(key)}>
            {name[lang]}
          </button>
        ))}
      </nav>

      {stories.map((s) => (
        <StoryCard key={s.id} story={s} />
      ))}

      <div aria-live="polite">
        {state === "loading" && (
          <div className="skeletons">
            <span className="sr">{t.loading}</span>
            {[0, 1, 2].slice(0, stories.length ? 1 : 3).map((n) => (
              <div key={n} className="skeleton" />
            ))}
          </div>
        )}
        {state === "failed" && (
          <div className="notice">
            <p>{t.failed}</p>
            <button onClick={() => load(topic, cursor)}>{t.retry}</button>
          </div>
        )}
        {state === "ready" && stories.length === 0 && (
          <div className="notice">
            <p>{t.empty}</p>
            {topic && <button onClick={() => setTopic(null)}>{t.showAll}</button>}
          </div>
        )}
      </div>
      {state === "ready" && cursor && (
        <button className="more" onClick={() => load(topic, cursor)}>
          {t.more}
        </button>
      )}
    </main>
  );
}
