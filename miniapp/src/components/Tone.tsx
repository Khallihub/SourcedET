"use client";

import type { SourceItem, StoryTone, Tone as ToneKey } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";
import { OutletMark } from "./OutletMark";

const TONES: { key: ToneKey; color: string }[] = [
  { key: "favourable", color: "#1f5fad" },
  { key: "neutral", color: "#7d8580" },
  { key: "critical", color: "#a3540a" },
];

/** Whole percentages that add up to 100: what rounding down left over goes to the largest remainders. */
function percentages(counts: number[]): number[] {
  const total = counts.reduce((a, b) => a + b, 0);
  const parts = counts.map((n) => ({ whole: Math.floor((n * 100) / total), rest: (n * 100) % total }));
  const left = 100 - parts.reduce((sum, p) => sum + p.whole, 0);
  for (const p of [...parts].sort((a, b) => b.rest - a.rest).slice(0, left)) p.whole += 1;
  return parts.map((p) => p.whole);
}

/** Share of positive, neutral and negative reports, and for each report the words that show it. */
export function Tone({ tone, items }: { tone: StoryTone | null; items: SourceItem[] }) {
  const { lang, t } = useLanguage();
  const read = (tone?.reports ?? []).flatMap((r) => {
    const item = items.find((i) => i.id === r.item_id);
    return item ? [{ ...r, item }] : [];
  });
  const clear = read.filter((r) => r.tone);
  if (clear.length < 2) return null;
  const share = percentages(TONES.map(({ key }) => clear.filter((r) => r.tone === key).length));
  const parts = TONES.map((x, i) => ({ ...x, percent: share[i] ?? 0 }));
  const subject = lang === "am" ? tone?.subject_am : tone?.subject_en;
  return (
    <section aria-labelledby="tone">
      <h2 className="section" id="tone">{t.tone}</h2>
      <div className="overflow-hidden rounded-[18px] border border-line bg-surface">
        <div className="px-4 pt-3.5 pb-3">
          {subject && <p className="mb-3 text-sm font-bold">{t.toneNote(subject)}</p>}
          <div className="flex h-3 gap-0.5 overflow-hidden rounded-full" aria-hidden="true">
            {parts.map(({ key, color, percent }) =>
              percent > 0 && <span key={key} style={{ width: `${percent}%`, background: color }} />)}
          </div>
          <dl className="mt-3 grid grid-cols-3 gap-2">
            {parts.map(({ key, color, percent }) => (
              <div key={key}>
                <dt className="flex items-center gap-1.5 text-xs text-muted">
                  <span className="size-2 flex-none rounded-full" style={{ background: color }} />
                  {t.toneKey[key]}
                </dt>
                <dd className="text-lg font-extrabold">{percent}%</dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 text-xs text-muted">{t.toneCount(clear.length, items.length)}</p>
        </div>
        <ul className="list-none divide-y divide-line border-t border-line p-0">
          {read.map((r) => (
            <li key={r.item_id} className="flex items-start gap-3 px-4 py-3">
              <OutletMark name={r.item.source} />
              <div className="min-w-0 flex-1 text-sm">
                <p className="flex items-center justify-between gap-2">
                  <a className="font-bold" href={`#report-${r.item_id}`}>{r.item.source}</a>
                  <span className="pill inline-flex items-center gap-1.5">
                    <span className="size-2 rounded-full border border-muted"
                      style={r.tone ? { background: TONES.find((x) => x.key === r.tone)?.color, border: 0 } : undefined} />
                    {r.tone ? t.toneKey[r.tone] : t.toneUnclear}
                  </span>
                </p>
                {r.quote && <p className="mt-1" lang={r.item.lang}>“{r.quote}”</p>}
                <p className="mt-1 text-xs text-muted">
                  {r.loaded ? <>{t.loaded}: <b lang={r.item.lang}>“{r.loaded}”</b></> : t.noLoaded}
                </p>
              </div>
            </li>
          ))}
        </ul>
      </div>
      <p className="mx-1 mt-2 text-xs text-muted">{t.toneLimits}</p>
    </section>
  );
}
