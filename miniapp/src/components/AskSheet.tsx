"use client";

import { useEffect, useRef, useState } from "react";
import { type Answer, ApiError, askNews } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { Sheet } from "./Sheet";
import { SourceLink } from "./SourceLink";

export function AskSheet({ onClose }: { onClose: () => void }) {
  const { t } = useLanguage();
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const current = new AbortController();
    pending.current = current;
    setBusy(true);
    setAnswer(null);
    setProblem(null);
    try {
      setAnswer(await askNews(question.trim(), current.signal));
    } catch (error) {
      if (current.signal.aborted) return;
      const status = error instanceof ApiError ? error.status : 0;
      setProblem(status === 401 ? t.onlyTelegram : status === 429 ? t.limit : t.unavailable);
    }
    setBusy(false);
  }

  return (
    <Sheet title={t.ask} onClose={onClose}>
      <p className="mb-3 text-sm text-muted">{t.askHint}</p>
      <form onSubmit={send}>
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          aria-label={t.askPlaceholder}
          placeholder={t.askPlaceholder}
          maxLength={300}
          rows={2}
          className="w-full resize-none rounded-xl border border-line bg-surface p-3"
        />
        <button className="more mt-2 disabled:opacity-50" disabled={busy || question.trim().length < 5}>
          {busy ? t.asking : t.send}
        </button>
      </form>
      <div aria-live="polite" className="mt-4">
        {problem && <p>{problem}</p>}
        {answer?.status === "declined" && <p>{t.declined}</p>}
        {answer?.status === "unavailable" && <p>{t.unavailable}</p>}
        {answer?.status === "answered" && (
          <>
            <p className="text-[17px]">{answer.answer}</p>
            <ul className="sources mt-4">
              {answer.citations.map((c) => (
                <li key={c.item_id}>
                  <SourceLink url={c.url}>
                    <span className="meta">
                      <span>{c.source}</span>
                    </span>
                    <span className="title">{c.title}</span>
                  </SourceLink>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </Sheet>
  );
}
