"use client";

import { useEffect, useState } from "react";
import { Overview } from "@/components/admin/Overview";
import { SettingsForm } from "@/components/admin/SettingsForm";
import { Sources } from "@/components/admin/Sources";
import { Stories } from "@/components/admin/Stories";
import { Field, field, primary, Problem, quiet } from "@/components/admin/ui";
import { call, forgetSecret, problem, readSecret, saveSecret } from "@/lib/admin";

const TABS = { Overview, Sources, Stories, Settings: SettingsForm };

export default function Admin() {
  const [state, setState] = useState<"checking" | "out" | "in">("checking");
  const [tab, setTab] = useState<keyof typeof TABS>("Overview");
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

  const Tab = TABS[tab];
  return (
    <main lang="en">
      <div className="mb-4 flex items-center justify-between gap-4">
        <h1 className="text-2xl font-bold">ZenaPulse admin</h1>
        {state === "in" && (
          <button className={quiet}
            onClick={() => {
              forgetSecret();
              setSecret("");
              setState("out");
            }}>
            Sign out
          </button>
        )}
      </div>
      {state === "out" && (
        <form className="space-y-4 rounded-xl bg-surface p-4"
          onSubmit={(e) => {
            e.preventDefault();
            saveSecret(secret);
            void enter();
          }}>
          <Field label="Admin secret" help="The ADMIN_SECRET value from the server.">
            <input className={field} type="password" autoComplete="current-password" required
              value={secret} onChange={(e) => setSecret(e.target.value)} />
          </Field>
          <Problem text={error} />
          <button className={primary}>Sign in</button>
        </form>
      )}
      {state === "in" && (
        <>
          <nav className="topics" aria-label="Admin sections">
            {(Object.keys(TABS) as (keyof typeof TABS)[]).map((name) => (
              <button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}>
                {name}
              </button>
            ))}
          </nav>
          <Tab />
        </>
      )}
    </main>
  );
}
