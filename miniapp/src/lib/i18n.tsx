"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import { savePreferences, signIn, type Preferences } from "./api";
import { telegram } from "./telegram";

export type Lang = "am" | "en";

const TEXT = {
  en: {
    tagline: "Each story once, with every outlet behind it",
    all: "All",
    mine: "My topics",
    choose: "Choose my topics",
    done: "Done",
    outlets: (n: number) => `1 story, ${n} sources`,
    stale: (names: string) => `Not updating right now: ${names}`,
    staleItem: "This source is not updating right now",
    language: { am: "Amharic", en: "English", mixed: "Amharic and English" },
    ask: "Ask the News",
    askHint: "Answers come only from the reports in ZenaPulse, with their sources.",
    askPlaceholder: "What do you want to know?",
    send: "Ask",
    asking: "Reading the reports",
    declined: "The reports we have do not answer this, so we will not guess.",
    unavailable: "Ask the News is not available right now. Please try again later.",
    limit: "You have reached today's question limit. Please come back tomorrow.",
    onlyTelegram: "Open ZenaPulse in Telegram to ask questions.",
    close: "Close",
    sources: "Who reported this",
    checked: "AI summary, checked against the sources below",
    noSummary: "No summary yet. Read the original reports below.",
    more: "Show more stories",
    loading: "Loading stories",
    empty: "No stories here yet.",
    showAll: "Show all topics",
    failed: "Could not load the news. Check your connection.",
    missing: "This story is no longer available.",
    retry: "Try again",
    back: "Back to all stories",
    read: "Read the original",
  },
  am: {
    tagline: "እያንዳንዱ ዜና አንድ ጊዜ፣ ከሁሉም ምንጮቹ ጋር",
    all: "ሁሉም",
    mine: "የእኔ ርዕሶች",
    choose: "ርዕሶቼን ምረጥ",
    done: "ጨርስ",
    outlets: (n: number) => `1 ዜና፣ ${n} ምንጮች`,
    stale: (names: string) => `አሁን እየታደሱ ያልሆኑ ምንጮች፦ ${names}`,
    staleItem: "ይህ ምንጭ አሁን እየታደሰ አይደለም",
    language: { am: "አማርኛ", en: "እንግሊዝኛ", mixed: "አማርኛ እና እንግሊዝኛ" },
    ask: "ዜናውን ይጠይቁ",
    askHint: "መልሶች የሚሰጡት በZenaPulse ውስጥ ካሉ ዘገባዎች ብቻ ነው፣ ከምንጮቻቸው ጋር።",
    askPlaceholder: "ምን ማወቅ ይፈልጋሉ?",
    send: "ጠይቅ",
    asking: "ዘገባዎቹን በማንበብ ላይ",
    declined: "ያሉን ዘገባዎች ይህንን አይመልሱም፤ ስለዚህ አንገምትም።",
    unavailable: "ይህ አገልግሎት አሁን አይገኝም። እባክዎ ቆይተው ይሞክሩ።",
    limit: "የዛሬውን የጥያቄ ገደብ ጨርሰዋል። እባክዎ ነገ ይመለሱ።",
    onlyTelegram: "ለመጠየቅ ZenaPulseን በቴሌግራም ይክፈቱ።",
    close: "ዝጋ",
    sources: "የዘገቡት ምንጮች",
    checked: "በAI የተዘጋጀ ማጠቃለያ፣ ከታች ካሉት ምንጮች ጋር የተመሳከረ",
    noSummary: "ማጠቃለያ ገና የለም። ዋናዎቹን ዘገባዎች ከታች ያንብቡ።",
    more: "ተጨማሪ ዜናዎች",
    loading: "ዜናዎች በመጫን ላይ",
    empty: "እዚህ ገና ዜና የለም።",
    showAll: "ሁሉንም ርዕሶች አሳይ",
    failed: "ዜናውን መጫን አልተቻለም። ግንኙነትዎን ያረጋግጡ።",
    missing: "ይህ ዜና አሁን አይገኝም።",
    retry: "እንደገና ይሞክሩ",
    back: "ወደ ሁሉም ዜናዎች",
    read: "ዋናውን ያንብቡ",
  },
} as const;

/** Keys match TOPICS in backend/app/pipeline/prompts.py. */
export const TOPICS: Record<string, Record<Lang, string>> = {
  banking_finance: { en: "Banking", am: "ባንክ" },
  economy_markets: { en: "Economy", am: "ኢኮኖሚ" },
  telecom_tech: { en: "Tech", am: "ቴክኖሎጂ" },
  energy_infrastructure: { en: "Infrastructure", am: "መሠረተ ልማት" },
  agriculture: { en: "Agriculture", am: "ግብርና" },
  trade_industry: { en: "Trade", am: "ንግድ" },
  policy_government: { en: "Government", am: "መንግሥት" },
  society: { en: "Society", am: "ማኅበረሰብ" },
  other: { en: "Other", am: "ሌላ" },
};

type Value = {
  lang: Lang;
  setLang: (l: Lang) => void;
  topics: string[]; // the reader's own choice
  setTopics: (t: string[]) => void;
  t: (typeof TEXT)[Lang];
};
const Context = createContext<Value | null>(null);

function readLocal(): Preferences {
  const language = localStorage.getItem("zena-lang") === "en" ? "en" : "am";
  const topics = (localStorage.getItem("zena-topics") ?? "").split(",").filter((k) => k in TOPICS);
  return { language, topics };
}

/** Language and topics are kept on the phone, and with the Telegram account when there is one. */
export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [prefs, setPrefs] = useState<Preferences>({ language: "am", topics: [] });
  const changed = useRef(false);

  const keep = (next: Preferences) => {
    localStorage.setItem("zena-lang", next.language);
    localStorage.setItem("zena-topics", next.topics.join(","));
    setPrefs(next);
  };
  useEffect(() => {
    setPrefs(readLocal());
    if (!telegram()) return;
    signIn()
      .then(({ preferences }) => {
        if (!changed.current) keep(preferences); // a tap made meanwhile wins
      })
      .catch(() => {}); // the phone's own copy still works
  }, []);
  useEffect(() => {
    document.documentElement.lang = prefs.language;
  }, [prefs.language]);

  const change = (part: Partial<Preferences>) => {
    changed.current = true;
    const next = { ...prefs, ...part };
    keep(next);
    if (telegram()) savePreferences(next).catch(() => {});
  };
  return (
    <Context.Provider
      value={{
        lang: prefs.language,
        setLang: (language) => change({ language }),
        topics: prefs.topics,
        setTopics: (topics) => change({ topics }),
        t: TEXT[prefs.language],
      }}
    >
      {children}
    </Context.Provider>
  );
}

export function useLanguage(): Value {
  const value = useContext(Context);
  if (!value) throw new Error("useLanguage needs LanguageProvider");
  return value;
}

export function timeAgo(iso: string, lang: Lang): string {
  const minutes = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60_000));
  const format = new Intl.RelativeTimeFormat(lang, { numeric: "auto", style: "short" });
  if (minutes < 60) return format.format(-minutes, "minute");
  if (minutes < 48 * 60) return format.format(-Math.round(minutes / 60), "hour");
  return format.format(-Math.round(minutes / 1440), "day");
}
