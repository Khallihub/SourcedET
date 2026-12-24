"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AskSheet } from "@/components/AskSheet";
import { StoryCard } from "@/components/StoryCard";
import { TopicSheet } from "@/components/TopicSheet";
import { getConfig, getFeed, type Story } from "@/lib/api";
import { TOPICS, useLanguage } from "@/lib/i18n";
import { telegram } from "@/lib/telegram";

export default function Feed() {
  const { lang, setLang, topics: mine, t } = useLanguage();
  const [topic, setTopic] = useState<string>("all"); // "all", "mine" or a topic
  const [shown, setShown] = useState<string[]>(Object.keys(TOPICS));
  const [canAsk, setCanAsk] = useState(true);
  const [sheet, setSheet] = useState<"ask" | "topics" | null>(null);
  const [stale, setStale] = useState<string[]>([]);
  const [stories, setStories] = useState<Story[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const request = useRef<AbortController | null>(null);

  const load = useCallback(async (wanted: string, from: string | null) => {
    request.current?.abort(); // a quick second tap must not show the first topic's answer
    const current = new AbortController();
    request.current = current;
    setState("loading");
    if (!from) setStories([]);
    try {
      const page = await getFeed(wanted ? wanted.split(",") : [], from, current.signal);
      if (current.signal.aborted) return;
      setStories((old) => {
        const known = new Set(old.map((s) => s.id));
        return [...old, ...page.stories.filter((s) => !known.has(s.id))];
      });
      setCursor(page.next_cursor);
      setStale(page.stale_publishers);
      setState("ready");
    } catch {
      if (!current.signal.aborted) setState("failed");
    }
  }, []);

  useEffect(() => {
    telegram()?.ready();
    telegram()?.expand();
    getConfig()
      .then((config) => {
        setShown(config.topics.filter((key) => key in TOPICS));
        setCanAsk(config.ask_enabled);
      })
      .catch(() => {}); // the built-in list is fine
  }, []);

  const wanted = topic === "all" ? "" : topic === "mine" ? mine.join(",") : topic;
  useEffect(() => {
    setCursor(null);
    void load(wanted, null);
    return () => request.current?.abort();
  }, [wanted, load]);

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
        <button aria-pressed={topic === "all"} onClick={() => setTopic("all")}>
          {t.all}
        </button>
        <button
          aria-pressed={topic === "mine"}
          onClick={() => {
            if (topic === "mine" || mine.length === 0) setSheet("topics"); // tap again to change
            setTopic("mine");
          }}
        >
          {t.mine}
        </button>
        {shown.map((key) => (
          <button key={key} aria-pressed={topic === key} onClick={() => setTopic(key)}>
            {TOPICS[key]?.[lang]}
          </button>
        ))}
      </nav>

      {canAsk && (
        <button
          className="mb-2.5 min-h-12 w-full rounded-xl border border-line px-4 text-left text-accent"
          onClick={() => setSheet("ask")}
        >
          {t.ask}
        </button>
      )}
      {stale.length > 0 && <p className="stale">{t.stale(stale.join(", "))}</p>}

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
            <button onClick={() => load(wanted, cursor)}>{t.retry}</button>
          </div>
        )}
        {state === "ready" && stories.length === 0 && (
          <div className="notice">
            <p>{t.empty}</p>
            {topic !== "all" && <button onClick={() => setTopic("all")}>{t.showAll}</button>}
          </div>
        )}
      </div>
      {state === "ready" && cursor && (
        <button className="more" onClick={() => load(wanted, cursor)}>
          {t.more}
        </button>
      )}
      {sheet === "ask" && <AskSheet onClose={() => setSheet(null)} />}
      {sheet === "topics" && <TopicSheet shown={shown} onClose={() => setSheet(null)} />}
    </main>
  );
}
