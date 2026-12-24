"use client";

import { useEffect, useState } from "react";
import { AuditLog, Overview } from "@/components/admin/Overview";
import { SettingsForm } from "@/components/admin/SettingsForm";
import { Sources } from "@/components/admin/Sources";
import { Stories } from "@/components/admin/Stories";
import { Field, field, primary, Problem } from "@/components/admin/ui";
import { Users } from "@/components/admin/Users";
import { call, forgetSecret, problem, readSecret, saveSecret } from "@/lib/admin";

const TABS = { Overview, Sources, Stories, Users, Settings: SettingsForm, "Audit log": AuditLog };
type TabName = keyof typeof TABS;

function Brand() {
  return (
    <div className="flex items-center gap-2.5">
      <span className="brand size-[38px]! rounded-[11px]! text-xl!" lang="am" aria-hidden="true">ዜ</span>
      <div className="leading-tight">
        <p className="font-display font-extrabold text-white">
          ZenaPulse <span className="text-gold" lang="am">ዜና</span>
        </p>
        <p className="text-xs text-mist">Admin console</p>
      </div>
    </div>
  );
}

export default function Admin() {
  const [state, setState] = useState<"checking" | "out" | "in">("checking");
  const [tab, setTab] = useState<TabName>("Overview");
  const [secret, setSecret] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function enter() {
    try {
      await call("/settings");
      setError(null);
      setState("in");
    } catch (e) {
      forgetSecret();
      setError(problem(e));
      setState("out");
    }
  }
  useEffect(() => {
    if (readSecret()) void enter();
    else setState("out");
  }, []);

  if (state !== "in")
    return (
      <div lang="en" className="flex min-h-dvh items-center justify-center p-4">
        {state === "out" && (
          <form className="w-full max-w-sm overflow-hidden rounded-[22px] border border-line bg-surface"
            onSubmit={(e) => {
              e.preventDefault();
              saveSecret(secret);
              void enter();
            }}>
            <div className="bg-forest p-5"><Brand /></div>
            <div className="tibeb" />
            <div className="space-y-4 p-5">
              <Field label="Admin secret" help="The ADMIN_SECRET value from the server.">
                <input className={field} type="password" autoComplete="current-password" required
                  value={secret} onChange={(e) => setSecret(e.target.value)} />
              </Field>
              <Problem text={error} />
              <button className={`${primary} w-full`}>Sign in</button>
            </div>
          </form>
        )}
      </div>
    );

  const Tab = TABS[tab];
  return (
    <div lang="en" className="min-h-dvh lg:flex">
      <aside className="relative flex flex-col gap-1 bg-forest px-3.5 pt-4 pb-2.5 text-[#d5e3db] lg:sticky lg:top-0 lg:h-dvh lg:w-[250px] lg:flex-none lg:py-5.5 lg:pr-6">
        <div className="tibeb-side absolute inset-y-0 right-0 hidden lg:block" />
        <div className="flex items-center justify-between px-2 pb-3 lg:pb-5">
          <Brand />
          <SignOut className="lg:hidden" onDone={() => { setSecret(""); setState("out"); }} />
        </div>
        <nav aria-label="Admin sections"
          className="-mx-3.5 flex gap-1 overflow-x-auto px-3.5 [scrollbar-width:none] lg:mx-0 lg:flex-col lg:px-0">
          {(Object.keys(TABS) as TabName[]).map((name) => (
            <button key={name} aria-current={tab === name ? "page" : undefined} onClick={() => setTab(name)}
              className="flex min-h-11 flex-none items-center gap-2.5 rounded-[10px] px-3 text-left text-sm font-semibold aria-[current=page]:bg-leaf aria-[current=page]:text-white">
              <span className={`size-1.5 rounded-full ${tab === name ? "bg-gold" : "bg-[#3f6e58]"}`} />
              {name}
            </button>
          ))}
        </nav>
        <SignOut className="mt-auto hidden self-start lg:block" onDone={() => { setSecret(""); setState("out"); }} />
      </aside>
      <div className="tibeb thin lg:hidden" />
      <div role="main" className="min-w-0 flex-1 px-4 py-6 lg:px-8 lg:py-7">
        <div className="mx-auto max-w-[1180px]"><Tab /></div>
      </div>
    </div>
  );
}

function SignOut({ className, onDone }: { className: string; onDone: () => void }) {
  return (
    <button className={`min-h-11 px-3 text-sm font-semibold ${className}`}
      onClick={() => {
        forgetSecret();
        onDone();
      }}>
      Sign out
    </button>
  );
}
