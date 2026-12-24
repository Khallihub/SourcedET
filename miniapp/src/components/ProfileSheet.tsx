"use client";

import { useEffect, useState } from "react";
import { askForPlus, ApiError, type Config, deleteMe, type Extras, saveExtras, signIn } from "@/lib/api";
import { TOPICS, useLanguage } from "@/lib/i18n";
import { mayMessage } from "@/lib/telegram";
import { Avatar } from "./Avatar";
import { Icon } from "./Icon";
import { PayPlus } from "./PayPlus";
import { LanguageSwitch } from "./LanguageSwitch";
import { Sheet } from "./Sheet";
import { Switch } from "./Switch";

const HOURS = [6, 7, 8, 9, 12, 18, 20, 21];

/** The reader's Telegram profile, plan and settings. */
export function ProfileSheet(props: { config: Config | null; onClose: () => void }) {
  const { lang, topics, setTopics, t, profile, setProfile } = useLanguage();
  const [state, setState] = useState<"loading" | "ready" | "guest" | "failed">(profile ? "ready" : "loading");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [city, setCity] = useState(profile?.city ?? "");
  const [occupation, setOccupation] = useState(profile?.occupation ?? "");

  useEffect(() => {
    let open = true;
    signIn()
      .then(({ user }) => {
        if (!open) return;
        setProfile(user);
        setCity(user.city);
        setOccupation(user.occupation);
        setState("ready");
      })
      .catch((e) => open && setState(e instanceof ApiError && e.status === 401 ? "guest" : "failed"));
    return () => {
      open = false;
    };
  }, [setProfile]);

  async function act(work: () => Promise<string>) {
    setBusy(true);
    setNote("");
    try {
      setNote(await work());
    } catch {
      setNote(t.notSaved);
    }
    setBusy(false);
  }
  const save = (part: Partial<Extras>) =>
    act(async () => {
      if (!profile) return "";
      const { digest, digest_hour } = profile;
      setProfile(await saveExtras({ city: profile.city, occupation: profile.occupation, digest, digest_hour, ...part }));
      return t.saved;
    });

  const box = "rounded-[18px] border border-line bg-surface p-4";
  const input = "mt-1 min-h-12 w-full rounded-xl border border-line bg-page px-3.5 text-base";
  const plus = profile?.plan === "plus";
  const until =
    profile?.plan_until &&
    new Intl.DateTimeFormat(lang === "am" ? "am-ET-u-ca-ethiopic" : "en-GB", { dateStyle: "long" })
      .format(new Date(profile.plan_until));

  const shown = props.config?.topics.filter((key) => key in TOPICS) ?? Object.keys(TOPICS);
  const hero = profile && (
    <div className="flex items-center gap-4">
      <span className="flex-none rounded-full bg-gold p-[3px]">
        <span className="block rounded-full bg-leaf [--accent:var(--gold)]">
          <Avatar name={profile.first_name} photo={profile.photo_url} size={70} />
        </span>
      </span>
      <div className="min-w-0">
        <p className="font-display text-[22px] leading-tight font-extrabold">
          {`${profile.first_name} ${profile.last_name}`.trim()}
        </p>
        {profile.username && <p className="mt-0.5 text-sm text-mist">@{profile.username}</p>}
        <p className="mt-2 flex flex-wrap gap-1.5 text-[11px] font-bold">
          <span className="flex items-center gap-1.5 rounded-md bg-white/12 px-2 py-0.5">
            <Icon name="telegram" size={12} />
            {t.fromTelegram}
          </span>
          <span className="rounded-md bg-gold px-2 py-0.5 font-extrabold text-forest">{plus ? "Premium" : t.free}</span>
        </p>
      </div>
    </div>
  );

  return (
    <Sheet title={t.profile} hero={hero} onClose={props.onClose}>
      <div className="space-y-3.5 pb-[env(safe-area-inset-bottom)]">
        {state === "loading" && <p className="text-muted">{t.loadingProfile}</p>}
        {state === "guest" && <p className={box}>{t.guest}</p>}
        {state === "failed" && <p className={box}>{t.unavailableProfile}</p>}

        {profile && props.config && (
          <section className={`${box} border-2 ${plus ? "border-[#e3a81b]!" : "border-forest! dark:border-gold!"}`}>
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-[15px] font-extrabold">{t.subscription}</h3>
              <span className="rounded-full bg-gold px-3 py-0.5 text-xs font-extrabold text-forest">
                {plus ? "Premium" : t.free}
              </span>
            </div>
            {plus ? (
              <p className="mt-1 text-sm text-muted">{until ? t.plusUntil(until) : t.plusOpen}</p>
            ) : (
              <>
                <p className="mt-2 flex flex-wrap items-baseline gap-x-2">
                  <span className="font-display text-[26px] leading-tight font-extrabold">Premium</span>
                  {props.config.plus_price_birr > 0 && (
                    <span className="text-sm text-muted">{t.price(props.config.plus_price_birr)}</span>
                  )}
                </p>
                <ul className="mt-3 space-y-2.5 border-t border-line pt-3.5 text-sm">
                  {[t.plusQuestions(props.config.plus_ask_per_day, props.config.free_ask_per_day), t.plusDigest].map((x) => (
                    <li key={x} className="flex gap-2.5">
                      <span className="mt-0.5 text-accent"><Icon name="tick" size={18} /></span>
                      {x}
                    </li>
                  ))}
                </ul>
                {props.config.plus_payment !== "off" ? (
                  <PayPlus config={props.config} blocked={profile.blocked}
                    onPaid={(paid) => {
                      setProfile(paid);
                      setNote(t.payDone);
                    }} />
                ) : profile.plus_requested_at ? (
                  <p className="mt-3.5 text-sm font-semibold text-accent">{t.plusAsked}</p>
                ) : (
                  <button className="more-button mt-4" disabled={busy || profile.blocked}
                    onClick={() => act(async () => {
                      setProfile(await askForPlus());
                      return "";
                    })}>
                    {t.askPlus}
                  </button>
                )}
                {props.config.plus_payment === "off" && (
                  <p className="mt-2 text-center text-xs text-muted">{t.noPayment}</p>
                )}
              </>
            )}
          </section>
        )}

        <section className={box}>
          <h3 className="mb-3 text-[15px] font-extrabold">{t.mine}</h3>
          <div className="flex flex-wrap gap-2">
            {shown.map((key) => (
              <button key={key} className="choice" aria-pressed={topics.includes(key)}
                onClick={() => setTopics(topics.includes(key) ? topics.filter((x) => x !== key) : [...topics, key])}>
                {TOPICS[key]?.[lang]}
              </button>
            ))}
          </div>
        </section>

        <h3 className="section mb-0!">{t.settings}</h3>
        <section className={`${box} space-y-3`}>
          <div>
            <p className="mb-2 text-[15px] font-semibold">{t.pickLanguage}</p>
            <LanguageSwitch full />
          </div>
          {plus && (
            <div className="border-t border-line pt-3">
              <div className="flex items-center justify-between gap-3 text-[15px] font-semibold">
                {t.digest}
                <Switch on={profile.digest} label={t.digest} disabled={busy}
                  onChange={async (on) => {
                    if (on && !(await mayMessage())) return setNote(t.digestRefused);
                    await save({ digest: on });
                  }} />
              </div>
              {profile.digest && (
                <label className="flex items-center justify-between gap-3">
                  {t.digestHour}
                  <select className="min-h-11 rounded-xl border border-line bg-page px-3" disabled={busy}
                    value={profile.digest_hour} onChange={(e) => save({ digest_hour: Number(e.target.value) })}>
                    {[...new Set([...HOURS, profile.digest_hour])].sort((a, b) => a - b).map((h) => (
                      <option key={h} value={h}>{`${String(h).padStart(2, "0")}:00`}</option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          )}
        </section>

        {profile && (
          <form className={`${box} space-y-3`}
            onSubmit={(e) => {
              e.preventDefault();
              void save({ city, occupation });
            }}>
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-[15px] font-extrabold">{t.aboutYou}</h3>
              <span className="pill">{t.optional}</span>
            </div>
            <label className="block text-sm font-semibold">
              {t.city}
              <input className={input} maxLength={60} autoComplete="address-level2" value={city}
                onChange={(e) => setCity(e.target.value)} />
            </label>
            <label className="block text-sm font-semibold">
              {t.occupation}
              <input className={input} maxLength={60} autoComplete="organization-title" value={occupation}
                onChange={(e) => setOccupation(e.target.value)} />
            </label>
            <button className="more-button" disabled={busy}>{t.save}</button>
          </form>
        )}
        <p role="status" className="min-h-6 text-center text-sm font-semibold">{note}</p>
        {profile && (
          <button className={`${box} min-h-13 w-full py-0! text-left text-[15px] font-semibold text-[#b3261e] dark:text-red-300`} disabled={busy}
            onClick={() => {
              if (!confirm(t.deleteSure)) return;
              void act(async () => {
                await deleteMe();
                setProfile(null);
                props.onClose();
                return "";
              });
            }}>
            {t.deleteMe}
          </button>
        )}
      </div>
    </Sheet>
  );
}
