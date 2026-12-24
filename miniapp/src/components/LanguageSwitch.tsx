"use client";

import { useLanguage } from "@/lib/i18n";

/** `full` writes the names out, for the settings. */
export function LanguageSwitch({ full }: { full?: boolean }) {
  const { lang, setLang, t } = useLanguage();
  return (
    <div className="lang" role="group" aria-label={t.pickLanguage}>
      <button lang="en" aria-label="English" aria-pressed={lang === "en"} onClick={() => setLang("en")}>
        {full ? "English" : "EN"}
      </button>
      <button lang="am" aria-label="አማርኛ" aria-pressed={lang === "am"} onClick={() => setLang("am")}>
        {full ? "አማርኛ" : "አማ"}
      </button>
    </div>
  );
}
