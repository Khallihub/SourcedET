"use client";

import { useLanguage } from "@/lib/i18n";

export function LanguageSwitch() {
  const { lang, setLang, t } = useLanguage();
  return (
    <div className="lang" role="group" aria-label={t.pickLanguage}>
      <button lang="en" aria-label="English" aria-pressed={lang === "en"} onClick={() => setLang("en")}>
        EN
      </button>
      <button lang="am" aria-label="አማርኛ" aria-pressed={lang === "am"} onClick={() => setLang("am")}>
        አማ
      </button>
    </div>
  );
}
