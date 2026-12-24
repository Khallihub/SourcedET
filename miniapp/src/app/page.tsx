"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { AskSheet } from "@/components/AskSheet";
import { Avatar } from "@/components/Avatar";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { Icon } from "@/components/Icon";
import { LanguageSwitch } from "@/components/LanguageSwitch";
import { Notice } from "@/components/Notice";
import { ProfileSheet } from "@/components/ProfileSheet";
import { StoryCard } from "@/components/StoryCard";
import { TopicSheet } from "@/components/TopicSheet";
import { type Config, getConfig, getFeed, type Story } from "@/lib/api";
import { partOfDay, timeAgo, today, TOPICS, useLanguage } from "@/lib/i18n";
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
  const [now, setNow] = useState<{ date: string; part: number } | null>(null); // set in the browser: the server may be in another day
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
  useEffect(() => setNow({ date: today(lang), part: partOfDay() }), [lang]);

  const wanted = topic === "all" ? "" : topic === "mine" ? mine.join(",") : topic;
  useEffect(() => {
    setCursor(null);
    void load(wanted, null);
    return () => request.current?.abort();
  }, [wanted, load]);

  const lead = top ?? stories[0];
  const rest = stories.filter((s) => s.id !== lead?.id);
  const title = (s: Story) => (lang === "am" ? s.title_am : s.title_en) ?? s.headline;

  return (
    <>
      <header className="hero">
        <div className="pt-[calc(14px+env(safe-area-inset-top))]! pb-3.5!">
          <div className="flex items-center justify-between gap-2.5">
            <div className="flex min-w-0 items-center gap-2.5">
              <span className="brand max-[374px]:hidden" lang="am" aria-hidden="true">ዜ</span>
              <div>
                <h1 className="text-[19px] leading-tight font-extrabold tracking-tight whitespace-nowrap">
                  ZenaPulse <span className="text-gold" lang="am">ዜና</span>
                </h1>
                <p className="mt-0.5 text-xs whitespace-nowrap text-mist">{now?.date ?? "\u00a0"}</p>
              </div>
            </div>
            <div className="flex flex-none items-center gap-1.5">
              <LanguageSwitch />
              <button className="flex size-11 items-center justify-center" aria-label={t.profile}
                onClick={() => setSheet("profile")}>
                <span className="flex size-10 items-center justify-center overflow-hidden rounded-full border-2 border-gold bg-leaf text-gold">
                  {profile ? <Avatar name={profile.first_name} photo={profile.photo_url} size={36} /> : <Icon name="user" />}
                </span>
              </button>
            </div>
          </div>
          <p className="mt-3.5 font-display text-[22px] leading-tight font-bold tracking-tight">
            {now ? t.greet[now.part] : "\u00a0"}
          </p>
          <div className="mt-1 flex min-h-6.5 items-center justify-between gap-3">
            <p className="text-[13px] leading-snug text-mist">{t.promise}</p>
            {stories[0] && (
              <p className="flex flex-none items-center gap-1.5 rounded-full bg-gold/14 px-2.5 py-1 text-xs font-bold whitespace-nowrap text-gold">
                <span className="live" />
                {timeAgo(stories[0].updated_at, lang)}
              </p>
            )}
          </div>
        </div>
      </header>
      <div className="tibeb" />
      <main>
        <nav className="topics" aria-label={t.all}>
          <button className="choice" aria-pressed={topic === "all"} onClick={() => setTopic("all")}>
            {t.all}
          </button>
          <button
            className="choice"
            aria-pressed={topic === "mine"}
            onClick={() => {
              if (topic === "mine" || mine.length === 0) setSheet("topics"); // tap again to change
              setTopic("mine");
            }}
          >
            {t.mine}
          </button>
          {shown.map((key) => (
            <button key={key} className="choice" aria-pressed={topic === key} onClick={() => setTopic(key)}>
              {TOPICS[key]?.[lang]}
            </button>
          ))}
        </nav>

        {stale.length > 0 && (
          <p className="stale">
            <Icon name="clock" size={18} />
            {t.stale(stale.join(", "))}
          </p>
        )}

        {lead && (
          <ErrorBoundary key={`lead-${lead.id}`} quiet>
            <StoryCard story={lead} lead={top ? t.top : t.latest} />
          </ErrorBoundary>
        )}
        {rest.length > 0 && <p className="section mt-5!">{t.rest}</p>}
        {rest.map((s) => (
          <ErrorBoundary key={s.id} quiet>
            <StoryCard story={s} />
          </ErrorBoundary>
        ))}

        <div aria-live="polite">
          {state === "loading" && (
            <div>
              <span className="sr">{t.loading}</span>
              {[0, 1, 2].slice(0, stories.length ? 1 : 3).map((n) => (
                <Bones key={n} />
              ))}
            </div>
          )}
          {state === "failed" && (
            <Notice kind="error" text={t.failed} action={t.retry} onAction={() => load(wanted, cursor)} />
          )}
          {state === "ready" && stories.length === 0 && (
            <Notice kind="empty" text={t.empty} action={topic === "all" ? undefined : t.showAll}
              onAction={() => setTopic("all")} />
          )}
        </div>
        {state === "ready" && cursor && (
          <button className="more-button" onClick={() => load(wanted, cursor)}>
            {t.more}
          </button>
        )}
        {canAsk && (
          <div className="pointer-events-none fixed inset-x-0 bottom-0 flex justify-center bg-linear-to-b from-transparent to-page to-55% pt-8 pb-[calc(20px+env(safe-area-inset-bottom))]">
            <button className="float pointer-events-auto" onClick={() => setSheet("ask")}>
              <span><Icon name="spark" /></span>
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
          <ProfileSheet config={config} onClose={() => setSheet(null)} />
        )}
        {sheet === "topics" && <TopicSheet shown={shown} onClose={() => setSheet(null)} />}
      </main>
    </>
  );
}

/** A card that is still loading. */
function Bones() {
  return (
    <div className="card" aria-hidden="true">
      <div className="bone h-2.5 w-24" />
      <div className="mt-3 flex gap-3">
        <div className="flex-1 space-y-2.5">
          <div className="bone h-4" />
          <div className="bone h-4 w-3/4" />
          <div className="bone h-3 w-11/12" />
        </div>
        <div className="bone size-[72px] rounded-xl" />
      </div>
      <div className="bone mt-3 h-5 w-36" />
    </div>
  );
}
