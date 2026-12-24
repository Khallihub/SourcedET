"use client";

import { type AdminStory, call } from "@/lib/admin";
import { Badge, primary, quiet } from "./ui";

const STANCE = { supports: "In favour", opposes: "Against", mixed: "Mixed" } as const;

/** The views on one story: a draft to judge, and what readers see now. */
export function ViewsReview({ story, act }: {
  story: AdminStory;
  act: (work: () => Promise<unknown>) => Promise<void>;
}) {
  const draft = story.views.filter((v) => !v.approved);
  const live = story.views.filter((v) => v.approved);
  // The time tells the server which draft was on this screen.
  const judge = (verdict: "approve" | "reject") =>
    act(() => call(`/stories/${story.id}/views/${verdict}`, "POST", { views_at: story.views_at }));
  return (
    <>
      {draft.length > 0 && (
        <section className="mt-4 rounded-2xl border border-line p-4" aria-label="Views to approve">
          <Badge tone="warn">Draft: readers do not see this</Badge>
          <p className="mt-2 text-sm text-muted">
            Written by AI. Open each report and check that this person or group really said it, and
            that the side is right.
            {live.length > 0 && " Approving replaces the views shown now."}
          </p>
          <Listed views={draft} />
          <div className="mt-3 flex flex-wrap gap-2.5">
            <button className={primary} onClick={() => judge("approve")}>Approve and show</button>
            <button className={quiet} onClick={() => judge("reject")}>Reject</button>
          </div>
        </section>
      )}
      {live.length > 0 && (
        <details className="mt-4 rounded-2xl border border-line p-4">
          <summary className="cursor-pointer font-semibold">
            {live.length} approved views, shown to readers
          </summary>
          <Listed views={live} />
          <button className={`${quiet} mt-3`}
            onClick={() => act(() => call(`/stories/${story.id}/views`, "DELETE"))}>
            Take away from readers
          </button>
        </details>
      )}
    </>
  );
}

function Listed({ views }: { views: AdminStory["views"] }) {
  return (
    <ul className="mt-3 divide-y divide-line">
      {views.map((v) => (
        <li key={`${v.holder_group}-${v.stance}`} className="space-y-1 py-3">
          <p className="text-[13px] font-bold text-muted">
            {STANCE[v.stance]} · {v.holder_group.replace("_", " ")}
          </p>
          <p><b>{v.holder_en}:</b> {v.view_en}</p>
          <p lang="am"><b>{v.holder_am}:</b> {v.view_am}</p>
          <a href={v.url} target="_blank" rel="noopener noreferrer"
            className="inline-flex min-h-11 items-center text-sm font-semibold text-accent">
            {v.publisher}: {v.title} ↗
          </a>
        </li>
      ))}
    </ul>
  );
}
