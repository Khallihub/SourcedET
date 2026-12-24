"use client";

import { createContext, useContext, useEffect, useState } from "react";

export type Lang = "am" | "en";

const TEXT = {
  en: {
    tagline: "Each story once, with every outlet behind it",
    all: "All",
    outlets: (n: number) => (n === 1 ? "1 outlet" : `${n} outlets`),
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
    outlets: (n: number) => `${n} ምንጭ${n === 1 ? "" : "ዎች"}`,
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

type Value = { lang: Lang; setLang: (l: Lang) => void; t: (typeof TEXT)[Lang] };
const Context = createContext<Value | null>(null);

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [lang, setState] = useState<Lang>("am");

  useEffect(() => {
    if (localStorage.getItem("zena-lang") === "en") setState("en");
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setLang = (next: Lang) => {
    localStorage.setItem("zena-lang", next);
    setState(next);
  };
  return <Context.Provider value={{ lang, setLang, t: TEXT[lang] }}>{children}</Context.Provider>;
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
