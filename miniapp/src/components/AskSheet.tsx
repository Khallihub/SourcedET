"use client";

import { useEffect, useRef, useState } from "react";
import { type Answer, ApiError, askNews } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { Cited } from "./Cited";
import { Icon } from "./Icon";
import { Sheet } from "./Sheet";
import { SourceLink } from "./SourceLink";

export type Suggestion = { question: string; storyId?: number };
type Turn = { question: string; answer?: Answer; problem?: string };

/** With `storyId`, every question is about that story. Each question stands on its own. */
export function AskSheet(props: {
  storyId?: number;
  suggestions: Suggestion[];
  onClose: () => void;
}) {
  const { lang, t } = useLanguage();
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    if (turns.length) end.current?.scrollIntoView({ block: "end" });
  }, [turns]);

  async function send(text: string, storyId = props.storyId) {
    const asked = text.trim().slice(0, 300);
    if (busy || asked.length < 5) return;
    const current = new AbortController();
    pending.current = current;
    setBusy(true);
    setQuestion("");
    setTurns((old) => [...old, { question: asked }]);
    const finish = (result: Partial<Turn>) =>
      setTurns((old) => [...old.slice(0, -1), { question: asked, ...result }]);
    try {
      finish({ answer: await askNews(asked, storyId, current.signal) });
    } catch (error) {
      if (current.signal.aborted) return;
      const status = error instanceof ApiError ? error.status : 0;
      setQuestion(asked); // so it can be sent again
      finish({
        problem: status === 401 ? t.onlyTelegram : status === 429 ? t.limit : t.unavailable,
      });
    }
    setBusy(false);
  }

  const footer = (
    <>
      {props.suggestions.length > 0 && (
        <div className="-mx-4 mb-3 flex gap-2 overflow-x-auto px-4 [scrollbar-width:none]">
          {props.suggestions.map((s) => (
            <button key={s.question} className="suggestion" disabled={busy}
              onClick={() => send(s.question, s.storyId)}>
              {s.question}
            </button>
          ))}
        </div>
      )}
      <form
        className="flex items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void send(question);
        }}
      >
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          aria-label={t.askPlaceholder}
          placeholder={t.askPlaceholder}
          maxLength={300}
          enterKeyHint="send"
          className="min-h-12 min-w-0 flex-1 rounded-full border border-line bg-page px-4 text-base"
        />
        <button
          aria-label={t.send}
          disabled={busy || question.trim().length < 5}
          className="flex size-12 flex-none items-center justify-center rounded-full bg-forest text-gold disabled:opacity-50"
        >
          <Icon name="send" />
        </button>
      </form>
    </>
  );

  return (
    <Sheet title={t.ask} gold={lang === "en" ? "ዜናውን ይጠይቁ" : undefined} icon={<Icon name="spark" />}
      note={props.storyId ? t.aboutStory : t.askHint} footer={footer}
      onClose={props.onClose}>
      <div className="flex flex-col gap-3" aria-live="polite">
        {turns.map((turn, i) => (
          <div key={i} className="contents">
            <p className="max-w-[85%] self-end rounded-[18px] rounded-br-sm bg-forest px-3.5 py-2.5 text-[15px] text-white">
              {turn.question}
            </p>
            <Reply turn={turn} />
          </div>
        ))}
      </div>
      <div ref={end} />
    </Sheet>
  );
}

function Reply({ turn: { answer, problem } }: { turn: Turn }) {
  const { t } = useLanguage();
  const bubble = "rounded-[18px] rounded-tl-sm border border-line bg-surface p-3.5 text-[15px]";
  if (!answer && !problem) return <p className={`${bubble} text-muted`}>{t.asking}</p>;
  if (answer?.status === "declined")
    return (
      <div className={`${bubble} border-dashed border-muted!`}>
        <p className="flex items-center gap-2 font-bold">
          <span className="text-on-note"><Icon name="search" size={18} /></span>
          {t.declinedTitle}
        </p>
        <p className="mt-1 text-sm text-muted">{t.declined}</p>
      </div>
    );
  if (answer?.status !== "answered") return <p className={bubble}>{problem ?? t.unavailable}</p>;
  return (
    <div className={bubble}>
      <p className="mb-2 flex items-center gap-1.5 text-xs font-bold text-accent">
        <Icon name="tick" size={14} />
        {t.grounded(new Set(answer.citations.map((c) => c.source)).size)}
      </p>
      <p>
        <Cited text={answer.answer ?? ""} ids={answer.citations.map((c) => c.item_id)} />
      </p>
      <ul className="-mx-3.5 mt-3 flex gap-2 overflow-x-auto px-3.5 [scrollbar-width:none]">
        {answer.citations.map((c, i) => (
          <li key={c.item_id}
            className="w-52 flex-none rounded-[14px] border border-line bg-page text-[13px] *:block *:p-3">
            <SourceLink url={c.url}>
              <span className="font-bold text-accent">
                <span className="mr-1.5 inline-flex size-[18px] items-center justify-center rounded-[5px] bg-forest text-[11px] font-extrabold text-gold">{i + 1}</span>
                {c.source}
              </span>
              <span className="mt-1.5 line-clamp-3 font-semibold">{c.title}</span>
            </SourceLink>
          </li>
        ))}
      </ul>
    </div>
  );
}
