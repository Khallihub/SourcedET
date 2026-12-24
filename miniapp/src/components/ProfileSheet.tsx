"use client";

import { useEffect, useState } from "react";
import { askForPlus, ApiError, type Config, deleteMe, type Extras, saveExtras, signIn } from "@/lib/api";
import { TOPICS, useLanguage } from "@/lib/i18n";
import { mayMessage } from "@/lib/telegram";
import { Avatar } from "./Avatar";
import { LanguageSwitch } from "./LanguageSwitch";
import { Sheet } from "./Sheet";

const HOURS = [6, 7, 8, 9, 12, 18, 20, 21];

/** The reader's Telegram profile, plan and settings. */
export function ProfileSheet(props: { config: Config | null; onTopics: () => void; onClose: () => void }) {
  const { lang, topics, t, profile, setProfile } = useLanguage();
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

  const box = "rounded-[18px] bg-surface p-4";
  const input = "mt-1 min-h-12 w-full rounded-xl border border-line bg-page px-3.5 text-base";
  const button = "min-h-11 rounded-xl border border-line px-4 text-sm font-semibold disabled:opacity-50";
  const plus = profile?.plan === "plus";
  const until =
    profile?.plan_until &&
    new Intl.DateTimeFormat(lang === "am" ? "am-ET-u-ca-ethiopic" : "en-GB", { dateStyle: "long" })
      .format(new Date(profile.plan_until));

  return (
    <Sheet title={t.profile} onClose={props.onClose}>
      <div className="space-y-3 pb-[env(safe-area-inset-bottom)]">
        {state === "loading" && <p className="text-muted">{t.loadingProfile}</p>}
        {state === "guest" && <p className={box}>{t.guest}</p>}
        {state === "failed" && <p className={box}>{t.unavailableProfile}</p>}
        {profile && (
          <section className={`${box} flex items-center gap-3.5`}>
            <Avatar name={profile.first_name} photo={profile.photo_url} size={60} />
            <div className="min-w-0">
              <p className="text-lg leading-snug font-extrabold">
                {`${profile.first_name} ${profile.last_name}`.trim()}
              </p>
              {profile.username && <p className="text-muted">@{profile.username}</p>}
              <p className="text-[13px] text-muted">{t.fromTelegram}</p>
            </div>
          </section>
        )}

        {profile && props.config && (
          <section className={box}>
            <div className="flex items-center justify-between gap-3">
              <h3 className="font-extrabold">{t.subscription}</h3>
              <span className="rounded-full bg-soft px-3 py-0.5 text-sm font-bold text-accent">
                {plus ? "Plus" : t.free}
              </span>
            </div>
            {plus ? (
              <p className="mt-1 text-sm text-muted">{until ? t.plusUntil(until) : t.plusOpen}</p>
            ) : (
              <>
                <p className="mt-2 font-semibold">
                  Plus
                  {props.config.plus_price_birr > 0 && ` · ${t.price(props.config.plus_price_birr)}`}
                </p>
                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[15px]">
                  <li>{t.plusQuestions(props.config.plus_ask_per_day, props.config.free_ask_per_day)}</li>
                  <li>{t.plusDigest}</li>
                </ul>
                {profile.plus_requested_at ? (
                  <p className="mt-3 text-sm font-semibold text-accent">{t.plusAsked}</p>
                ) : (
                  <button className="more mt-3" disabled={busy || profile.blocked}
                    onClick={() => act(async () => {
                      setProfile(await askForPlus());
                      return "";
                    })}>
                    {t.askPlus}
                  </button>
                )}
                <p className="mt-2 text-[13px] text-muted">{t.noPayment}</p>
              </>
            )}
          </section>
        )}

        <section className={`${box} space-y-3`}>
          <h3 className="font-extrabold">{t.settings}</h3>
          <div className="flex items-center justify-between gap-3">
            {t.pickLanguage}
            <LanguageSwitch />
          </div>
          <div className="flex items-center justify-between gap-3 border-t border-line pt-3">
            <span>
              {t.mine}
              <span className="block text-[13px] text-muted">
                {topics.map((key) => TOPICS[key]?.[lang]).join(", ") || t.all}
              </span>
            </span>
            <button className={`${button} flex-none`} onClick={props.onTopics}>{t.change}</button>
          </div>
          {plus && (
            <div className="border-t border-line pt-3">
              <label className="flex min-h-11 items-center justify-between gap-3">
                {t.digest}
                <input type="checkbox" className="size-6 accent-(--button)" checked={profile.digest} disabled={busy}
                  onChange={async (e) => {
                    const on = e.target.checked;
                    if (on && !(await mayMessage())) return setNote(t.digestRefused);
                    await save({ digest: on });
                  }} />
              </label>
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
            <h3 className="font-extrabold">
              {t.aboutYou} <span className="font-normal text-muted">({t.optional})</span>
            </h3>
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
            <button className={button} disabled={busy}>{t.save}</button>
          </form>
        )}
        <p role="status" className="min-h-6 text-center text-sm font-semibold">{note}</p>
        {profile && (
          <button className="min-h-11 w-full text-sm text-red-700 dark:text-red-400" disabled={busy}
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
