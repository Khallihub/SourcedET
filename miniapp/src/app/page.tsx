"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { AskSheet } from "@/components/AskSheet";
import { Avatar } from "@/components/Avatar";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { Icon } from "@/components/Icon";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { ProfileSheet } from "@/components/ProfileSheet";
import { StoryCard } from "@/components/StoryCard";
import { TopicSheet } from "@/components/TopicSheet";
import { type Config, getConfig, getFeed, type Story } from "@/lib/api";
import { today, TOPICS, useLanguage } from "@/lib/i18n";
import { startStory, telegram } from "@/lib/telegram";

export default function Feed() {
  const { lang, topics: mine, t, profile } = useLanguage();
  const [topic, setTopic] = useState<string>("all"); // "all", "mine" or a topic
  const [shown, setShown] = useState<string[]>(Object.keys(TOPICS));
  const [config, setConfig] = useState<Config | null>(null);
  const canAsk = config?.ask_enabled ?? true;
  const [sheet, setSheet] = useState<"ask" | "topics" | "profile" | null>(null);
  const [stale, setStale] = useState<string[]>([]);
  const [top, setTop] = useState<Story | null>(null);
  const [date, setDate] = useState(""); // set in the browser: the server may be in another day
  const router = useRouter();
  const [stories, setStories] = useState<Story[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const request = useRef<AbortController | null>(null);

  const load = useCallback(async (wanted: string, from: string | null) => {
    request.current?.abort(); // a quick second tap must not show the first topic's answer
    const current = new AbortController();
    request.current = current;
    setState("loading");
    if (!from) {
      setStories([]);
      setTop(null);
    }
    try {
      const page = await getFeed(wanted ? wanted.split(",") : [], from, current.signal);
      if (current.signal.aborted) return;
      setStories((old) => {
        const known = new Set(old.map((s) => s.id));
        return [...old, ...page.stories.filter((s) => !known.has(s.id))];
      });
      if (!from) setTop(page.top);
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
    const shared = startStory();
    if (shared) router.push(`/story/${shared}`);
    getConfig()
      .then((config) => {
        setShown(config.topics.filter((key) => key in TOPICS));
        setConfig(config);
      })
      .catch(() => {}); // the built-in list is fine
  }, [router]);
  useEffect(() => setDate(today(lang)), [lang]);

  const wanted = topic === "all" ? "" : topic === "mine" ? mine.join(",") : topic;
  useEffect(() => {
    setCursor(null);
    void load(wanted, null);
    return () => request.current?.abort();
  }, [wanted, load]);

  const lead = top ?? stories[0];
  const title = (s: Story) => (lang === "am" ? s.title_am : s.title_en) ?? s.headline;

  return (
    <main>
      <header className="top">
        <div className="flex items-center gap-2.5">
          <span className="hidden size-10 flex-none items-center justify-center rounded-xl bg-night text-mint min-[375px]:flex">
            <Icon name="pulse" size={22} />
          </span>
          <div>
            <h1>
              ZenaPulse <span className="text-accent" lang="am">ዜና</span>
            </h1>
            <p>{date || "\u00a0"}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <LanguageSwitch />
          <button className="flex size-11 items-center justify-center" aria-label={t.profile}
            onClick={() => setSheet("profile")}>
            {profile ? (
              <Avatar name={profile.first_name} photo={profile.photo_url} size={40} />
            ) : (
              <span className="flex size-10 items-center justify-center rounded-full bg-surface">
                <Icon name="user" />
              </span>
            )}
          </button>
        </div>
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

      {stale.length > 0 && <p className="stale">{t.stale(stale.join(", "))}</p>}

      {lead && (
        <ErrorBoundary key={`lead-${lead.id}`} quiet>
          <StoryCard story={lead} lead={top ? t.top : t.latest} />
        </ErrorBoundary>
      )}
      {stories.filter((s) => s.id !== lead?.id).map((s) => (
        <ErrorBoundary key={s.id} quiet>
          <StoryCard story={s} />
        </ErrorBoundary>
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
      {canAsk && (
        <div className="pointer-events-none fixed inset-x-0 bottom-0 flex justify-center bg-linear-to-b from-transparent to-page to-55% pt-8 pb-[calc(20px+env(safe-area-inset-bottom))]">
          <button className="float pointer-events-auto" onClick={() => setSheet("ask")}>
            <Icon name="ask" />
            {t.ask}
          </button>
        </div>
      )}
      {sheet === "ask" && (
        <ErrorBoundary onRetry={() => setSheet(null)}>
          <AskSheet
            suggestions={[
              { question: t.whatsNew },
              ...[...new Set([lead, ...stories])]
                .filter((s) => s !== undefined)
                .slice(0, 2)
                .map((s) => ({ question: t.tellMore(title(s)), storyId: s.id })),
            ]}
            onClose={() => setSheet(null)}
          />
        </ErrorBoundary>
      )}
      {sheet === "profile" && (
        <ProfileSheet config={config} onTopics={() => setSheet("topics")}
          onClose={() => setSheet((now) => (now === "profile" ? null : now))} />
      )}
      {sheet === "topics" && <TopicSheet shown={shown} onClose={() => setSheet(null)} />}
    </main>
  );
}
