"use client";

import { createContext, useContext, useEffect, useRef, useState } from "react";
import { savePreferences, signIn, type Preferences, type Profile } from "./api";
import { telegram } from "./telegram";

export type Lang = "am" | "en";

const TEXT = {
  en: {
    greet: ["Good morning, Addis", "Good afternoon, Addis", "Good evening, Addis"],
    promise: "Each story once, with every source",
    rest: "More stories",
    cited: (n: number, all: number) => `${n} of ${all} reports cited`,
    grounded: (n: number) => (n === 1 ? "Based on 1 source" : `Based on ${n} sources`),
    all: "All",
    mine: "My topics",
    choose: "Choose my topics",
    photo: (name: string) => `Photo: ${name}`,
    profile: "Profile and settings",
    loadingProfile: "Loading your profile",
    guest: "Open Zena Plus in Telegram to see your profile and subscription.",
    unavailableProfile: "Could not load your profile. Please try again later.",
    fromTelegram: "From your Telegram account",
    subscription: "Subscription",
    free: "Free",
    price: (birr: number) => `${birr} birr a month`,
    plusUntil: (day: string) => `Your Premium plan runs until ${day}.`,
    plusOpen: "Your Premium plan has no end date.",
    plusQuestions: (n: number, now: number) => `${n} questions a day instead of ${now}`,
    plusDigest: "A daily digest of your topics from our bot",
    askPlus: "Ask for Premium",
    plusAsked: "Your request was sent. We will look at it soon.",
    noPayment: "You pay nothing in the app.",
    payPlus: (birr: number) => `Pay ${birr} birr`,
    payNote: "With Telebirr or bank, on Chapa's page. Chapa adds a small fee. One payment for 30 days, it does not renew by itself.",
    payTest: "Test mode: no real money is taken.",
    payWaiting: "Finish the payment on the page that opened. This screen updates by itself.",
    payCheck: "I have paid, check now",
    payNotYet: "The payment has not arrived yet.",
    payFailed: "The payment page did not open. Please try again.",
    payDone: "Thank you. Premium is on.",
    settings: "Settings",
    digest: "Daily digest",
    digestHour: "Send it at (Addis Ababa time)",
    digestRefused: "Allow messages from the bot to get the digest.",
    aboutYou: "About you",
    optional: "optional",
    city: "City",
    occupation: "Work",
    save: "Save",
    saved: "Saved",
    notSaved: "Could not save. Please try again.",
    deleteMe: "Delete my data",
    deleteSure: "Delete your profile, choices and plan from Zena Plus? This cannot be undone.",
    pickLanguage: "Language",
    top: "Top story",
    latest: "Latest",
    outletCount: "outlets",
    languages: "languages",
    span: "between first and last report",
    views: "Different views",
    viewsNote: "What each side is reported to say. Zena Plus takes no side.",
    stance: { supports: "In favour", opposes: "Against", mixed: "Mixed or asking questions" },
    group: {
      government: "Government", ruling_party: "Ruling party", opposition: "Opposition",
      experts: "Expert", commentators: "Commentary", civil_society: "Civil society",
      residents: "Residents", business: "Business", international: "International", other: "Other",
    } as Record<string, string>,
    kind: {
      state: "state media", local: "Ethiopian media", international: "international media",
      rights: "rights group", analysis: "analysis",
    } as Record<string, string>,
    reports: (n: number) => `${n} reports`,
    differs: "Where outlets differ",
    tone: "Tone of the coverage",
    toneNote: (subject: string) => `Towards: ${subject}`,
    toneKey: { favourable: "Positive", neutral: "Neutral", critical: "Negative" },
    toneUnclear: "Unclear",
    toneCount: (n: number, all: number) => `Percentages of ${n} of ${all} reports, where two AI readings agreed.`,
    toneLimits: "AI reads only the headline and first lines of each report, and can be wrong. Reporting bad news is not negative tone.",
    loaded: "Loaded words",
    noLoaded: "No loaded words found",
    coverage: "How each outlet tells it",
    coverageNote: "What each report puts first, as described by AI.",
    share: "Share this story",
    copied: "Link copied",
    via: { telegram: "Telegram", rss: "RSS", webpage: "Website" } as Record<string, string>,
    readOn: (name: string) => `Read on ${name}`,
    askStory: "Ask about this story",
    aboutStory: "Answers come only from the reports on this story.",
    whatsNew: "What is the latest news today?",
    tellMore: (title: string) => `Tell me more: ${title}`,
    storyQuestions: ["What happened?", "Who does this affect?"],
    differQuestion: "Where do the outlets differ?",
    declinedTitle: "Not found in our reports",
    done: "Done",
    outlets: (n: number) => `1 story, ${n} sources`,
    stale: (names: string) => `Not updating right now: ${names}`,
    staleItem: "This source is not updating right now",
    language: { am: "Amharic", en: "English", mixed: "Amharic and English" },
    ask: "Ask the News",
    askHint: "Ask about the news. I answer only from the reports we collected, and show the sources.",
    askPlaceholder: "Ask about the news",
    send: "Ask",
    asking: "Reading the reports",
    declined: "I answer only from the news reports we collected, and none of them cover this. I do not guess. Try a question below, or ask about something in the news.",
    unavailable: "Ask the News is not available right now. Please try again later.",
    limit: "You have reached today's question limit. Please come back tomorrow.",
    onlyTelegram: "Open Zena Plus in Telegram to ask questions.",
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
    broken: "This part could not be shown.",
    retry: "Try again",
    back: "Back to all stories",
  },
  am: {
    greet: ["እንደምን አደሩ", "እንደምን ዋሉ", "እንደምን አመሹ"],
    promise: "እያንዳንዱ ዜና አንድ ጊዜ፣ ከሁሉም ምንጮቹ ጋር",
    rest: "ተጨማሪ ዜናዎች",
    cited: (n: number, all: number) => `ከ${all} ዘገባዎች ${n} ተጠቅሰዋል`,
    grounded: (n: number) => `በ${n} ${n === 1 ? "ምንጭ" : "ምንጮች"} ላይ የተመሠረተ`,
    all: "ሁሉም",
    mine: "የእኔ ርዕሶች",
    choose: "ርዕሶቼን ምረጥ",
    photo: (name: string) => `ፎቶ፦ ${name}`,
    profile: "መገለጫ እና ቅንብሮች",
    loadingProfile: "መገለጫዎ በመጫን ላይ",
    guest: "መገለጫዎን እና ምዝገባዎን ለማየት ዜና ፕላስን በቴሌግራም ይክፈቱ።",
    unavailableProfile: "መገለጫዎን መጫን አልተቻለም። እባክዎ ቆይተው ይሞክሩ።",
    fromTelegram: "ከቴሌግራም መለያዎ የተወሰደ",
    subscription: "ምዝገባ",
    free: "ነፃ",
    price: (birr: number) => `በወር ${birr} ብር`,
    plusUntil: (day: string) => `የPremium ምዝገባዎ እስከ ${day} ይቆያል።`,
    plusOpen: "የPremium ምዝገባዎ ማብቂያ ቀን የለውም።",
    plusQuestions: (n: number, now: number) => `በቀን ከ${now} ይልቅ ${n} ጥያቄዎች`,
    plusDigest: "በየቀኑ የርዕሶችዎ ዋና ዋና ዜናዎች ከቦታችን",
    askPlus: "Premium ይጠይቁ",
    plusAsked: "ጥያቄዎ ተልኳል። በቅርቡ እናየዋለን።",
    noPayment: "በመተግበሪያው ውስጥ ምንም አይከፍሉም።",
    payPlus: (birr: number) => `${birr} ብር ይክፈሉ`,
    payNote: "በቴሌብር ወይም በባንክ፣ በChapa ገጽ ላይ። Chapa አነስተኛ ክፍያ ይጨምራል። ለ30 ቀናት አንድ ክፍያ ነው፣ በራሱ አይታደስም።",
    payTest: "የሙከራ ሁኔታ፦ እውነተኛ ገንዘብ አይቆረጥም።",
    payWaiting: "ክፍያውን በተከፈተው ገጽ ላይ ያጠናቅቁ። ይህ ገጽ በራሱ ይታደሳል።",
    payCheck: "ከፍያለሁ፣ አሁን ያረጋግጡ",
    payNotYet: "ክፍያው ገና አልደረሰም።",
    payFailed: "የክፍያ ገጹ አልተከፈተም። እባክዎ እንደገና ይሞክሩ።",
    payDone: "እናመሰግናለን። Premium ተከፍቷል።",
    settings: "ቅንብሮች",
    digest: "ዕለታዊ የዜና ማጠቃለያ",
    digestHour: "የሚላክበት ሰዓት (በአዲስ አበባ፣ 24 ሰዓት አቆጣጠር)",
    digestRefused: "ማጠቃለያውን ለማግኘት ቦቱ መልእክት እንዲልክልዎ ይፍቀዱ።",
    aboutYou: "ስለ እርስዎ",
    optional: "አማራጭ",
    city: "ከተማ",
    occupation: "ሥራ",
    save: "አስቀምጥ",
    saved: "ተቀምጧል",
    notSaved: "ማስቀመጥ አልተቻለም። እባክዎ እንደገና ይሞክሩ።",
    deleteMe: "መረጃዬን ሰርዝ",
    deleteSure: "መገለጫዎ፣ ምርጫዎችዎ እና ምዝገባዎ ከዜና ፕላስ ይሰረዙ? ይህ ሊመለስ አይችልም።",
    pickLanguage: "ቋንቋ",
    top: "ዋና ዜና",
    latest: "የቅርብ ጊዜ",
    outletCount: "ምንጮች",
    languages: "ቋንቋዎች",
    span: "ከመጀመሪያው እስከ መጨረሻው ዘገባ",
    views: "የተለያዩ አመለካከቶች",
    viewsNote: "እያንዳንዱ ወገን ተናገረ የተባለው። ዜና ፕላስ ለማንም አይወግንም።",
    stance: { supports: "የሚደግፉ", opposes: "የሚቃወሙ", mixed: "ቅይጥ ወይም ጥያቄ ያላቸው" },
    group: {
      government: "መንግሥት", ruling_party: "ገዥው ፓርቲ", opposition: "ተቃዋሚ",
      experts: "ባለሙያ", commentators: "አስተያየት", civil_society: "ሲቪል ማኅበረሰብ",
      residents: "ነዋሪዎች", business: "ንግድ", international: "ዓለም አቀፍ", other: "ሌላ",
    } as Record<string, string>,
    kind: {
      state: "የመንግሥት ሚዲያ", local: "የኢትዮጵያ ሚዲያ", international: "ዓለም አቀፍ ሚዲያ",
      rights: "የመብት ድርጅት", analysis: "ትንታኔ",
    } as Record<string, string>,
    reports: (n: number) => `${n} ዘገባዎች`,
    differs: "ምንጮቹ የሚለያዩበት",
    tone: "የዘገባዎቹ ቃና",
    toneNote: (subject: string) => `ስለ፦ ${subject}`,
    toneKey: { favourable: "አዎንታዊ", neutral: "ገለልተኛ", critical: "አሉታዊ" },
    toneUnclear: "ግልጽ ያልሆነ",
    toneCount: (n: number, all: number) => `መቶኛው ከ${all} ዘገባዎች ሁለት የAI ንባቦች በተስማሙባቸው ${n} ላይ የተሠላ ነው።`,
    toneLimits: "AI የሚያነበው የእያንዳንዱን ዘገባ ርዕስና የመጀመሪያ መስመሮች ብቻ ነው፣ ሊሳሳትም ይችላል። መጥፎ ዜና መዘገብ አሉታዊ ቃና አይደለም።",
    loaded: "ስሜት አዘል ቃላት",
    noLoaded: "ስሜት አዘል ቃላት አልተገኙም",
    coverage: "እያንዳንዱ ምንጭ እንዴት እንደዘገበው",
    coverageNote: "እያንዳንዱ ዘገባ ያስቀደመው ነጥብ፣ በAI የተገለጸ።",
    share: "ይህን ዜና አጋራ",
    copied: "ሊንኩ ተቀድቷል",
    via: { telegram: "ቴሌግራም", rss: "RSS", webpage: "ድረ ገጽ" } as Record<string, string>,
    readOn: (name: string) => `በ${name} ላይ ያንብቡ`,
    askStory: "ስለዚህ ዜና ይጠይቁ",
    aboutStory: "መልሶች የሚሰጡት በዚህ ዜና ላይ ካሉ ዘገባዎች ብቻ ነው።",
    whatsNew: "የዛሬ ዋና ዋና ዜናዎች ምንድን ናቸው?",
    tellMore: (title: string) => `ስለዚህ ተጨማሪ ንገሩኝ፦ ${title}`,
    storyQuestions: ["ምን ተፈጠረ?", "ማንን ይመለከታል?"],
    differQuestion: "ምንጮቹ የሚለያዩት የት ላይ ነው?",
    declinedTitle: "በዘገባዎቻችን ውስጥ አልተገኘም",
    done: "ጨርስ",
    outlets: (n: number) => `1 ዜና፣ ${n} ምንጮች`,
    stale: (names: string) => `አሁን እየታደሱ ያልሆኑ ምንጮች፦ ${names}`,
    staleItem: "ይህ ምንጭ አሁን እየታደሰ አይደለም",
    language: { am: "አማርኛ", en: "እንግሊዝኛ", mixed: "አማርኛ እና እንግሊዝኛ" },
    ask: "ዜናውን ይጠይቁ",
    askHint: "ስለ ዜና ይጠይቁ። መልስ የምሰጠው ከሰበሰብናቸው ዘገባዎች ብቻ ነው፣ ከምንጮቻቸው ጋር።",
    askPlaceholder: "ስለ ዜና ይጠይቁ",
    send: "ጠይቅ",
    asking: "ዘገባዎቹን በማንበብ ላይ",
    declined: "መልስ የምሰጠው ከሰበሰብናቸው የዜና ዘገባዎች ብቻ ነው፤ ይህ ግን በውስጣቸው የለም። አልገምትም። ከታች ካሉት ጥያቄዎች አንዱን ይሞክሩ ወይም ስለ ዜና ይጠይቁ።",
    unavailable: "ይህ አገልግሎት አሁን አይገኝም። እባክዎ ቆይተው ይሞክሩ።",
    limit: "የዛሬውን የጥያቄ ገደብ ጨርሰዋል። እባክዎ ነገ ይመለሱ።",
    onlyTelegram: "ለመጠየቅ ዜና ፕላስን በቴሌግራም ይክፈቱ።",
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
    broken: "ይህን ክፍል ማሳየት አልተቻለም።",
    retry: "እንደገና ይሞክሩ",
    back: "ወደ ሁሉም ዜናዎች",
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

export const TOPIC_COLORS: Record<string, string> = {
  banking_finance: "#0b6b3e",
  economy_markets: "#0e6e74",
  telecom_tech: "#1f5fad",
  energy_infrastructure: "#9a4a06",
  agriculture: "#4f6b0e",
  trade_industry: "#9b2c5a",
  policy_government: "#6d3b8f",
  society: "#b3261e",
  other: "#6b5e50",
};

type Value = {
  lang: Lang;
  setLang: (l: Lang) => void;
  topics: string[]; // the reader's own choice
  setTopics: (t: string[]) => void;
  t: (typeof TEXT)[Lang];
  profile: Profile | null; // null until Telegram signed the reader in
  setProfile: (p: Profile | null) => void;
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
  const [profile, setProfile] = useState<Profile | null>(null);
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
      .then(({ user, preferences }) => {
        setProfile(user);
        if (!changed.current) keep(preferences); // a tap made meanwhile wins
      })
      .catch(() => {}); // the phone's own copy still works
  }, []);
  useEffect(() => {
    const app = telegram();
    if (!app) return;
    const paint = () => {
      document.documentElement.dataset.theme = app.colorScheme;
    };
    paint();
    app.onEvent("themeChanged", paint);
    return () => app.offEvent("themeChanged", paint);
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
        profile,
        setProfile,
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

/** Today in Addis Ababa, in the Ethiopian calendar for Amharic. */
export const today = (lang: Lang) =>
  new Intl.DateTimeFormat(lang === "am" ? "am-ET-u-ca-ethiopic" : "en-GB", {
    weekday: lang === "am" ? "long" : "short",
    day: "numeric",
    month: "long",
    timeZone: "Africa/Addis_Ababa",
  }).format(new Date());

/** Morning, afternoon or evening in Addis Ababa, as 0, 1 or 2: the place in `t.greet`. */
export const partOfDay = () => {
  const hour = (new Date().getUTCHours() + 3) % 24; // Ethiopia has no summer time
  return hour >= 5 && hour < 12 ? 0 : hour >= 12 && hour < 18 ? 1 : 2;
};

/** How long a story has been covered, for example "3 hr". */
export function timeSpan(times: string[], lang: Lang): string {
  const at = times.map((t) => Date.parse(t));
  const minutes = Math.round((Math.max(...at) - Math.min(...at)) / 60_000);
  const [value, unit] =
    minutes < 60 ? [minutes, "minute"]
    : minutes < 48 * 60 ? [Math.round(minutes / 60), "hour"]
    : [Math.round(minutes / 1440), "day"];
  const options = { style: "unit", unit, unitDisplay: "short" } as Intl.NumberFormatOptions;
  return new Intl.NumberFormat(lang, options).format(value as number);
}
