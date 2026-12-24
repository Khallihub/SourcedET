"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { checkPayment, type Config, type Profile, startPayment } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { openSource } from "@/lib/telegram";

const EVERY = 6_000;
const GIVE_UP = 10 * 60_000;

/** Pays on Chapa's page in the phone's browser, then waits here until the server has seen the money. */
export function PayPlus(props: { config: Config; blocked: boolean; onPaid: (profile: Profile) => void }) {
  const { t } = useLanguage();
  const [page, setPage] = useState<string | null>(null); // Chapa's page, once started
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const onPaid = useRef(props.onPaid);
  useEffect(() => {
    onPaid.current = props.onPaid;
  });

  const check = useCallback(async () => {
    const profile = await checkPayment();
    if (profile.plan === "plus") onPaid.current(profile);
    return profile.plan === "plus";
  }, []);

  useEffect(() => {
    const quiet = () => void check().catch(() => {}); // the button below reports problems
    quiet(); // a payment finished while the app was closed
    const back = () => document.visibilityState === "visible" && quiet();
    document.addEventListener("visibilitychange", back);
    const timer = page ? setInterval(back, EVERY) : undefined;
    const stop = setTimeout(() => clearInterval(timer), GIVE_UP);
    return () => {
      document.removeEventListener("visibilitychange", back);
      clearInterval(timer);
      clearTimeout(stop);
    };
  }, [page, check]);

  async function act(work: () => Promise<string>, failed: string) {
    setBusy(true);
    setNote("");
    setNote(await work().catch(() => failed));
    setBusy(false);
  }
  const pay = () =>
    act(async () => {
      const { checkout_url } = await startPayment();
      setPage(checkout_url);
      if (!openSource(checkout_url)) window.open(checkout_url, "_blank", "noopener");
      return "";
    }, t.payFailed);

  return (
    <div className="mt-4 space-y-2 text-center">
      {props.config.plus_payment === "test" && (
        <p className="rounded-xl bg-gold px-3 py-1.5 text-sm font-bold text-forest">{t.payTest}</p>
      )}
      <button className="more-button" disabled={busy || props.blocked} onClick={pay}>
        {t.payPlus(props.config.plus_price_birr)}
      </button>
      {page && (
        <>
          <p className="text-sm">{t.payWaiting}</p>
          <button className="min-h-11 text-sm font-bold text-accent underline" disabled={busy}
            onClick={() => act(async () => ((await check()) ? "" : t.payNotYet), t.payNotYet)}>
            {t.payCheck}
          </button>
        </>
      )}
      <p role="status" className="text-sm font-semibold empty:hidden">{note}</p>
      <p className="text-xs text-muted">{t.payNote}</p>
    </div>
  );
}
