"""Group items that report the same event into stories.

For each new item (oldest first), pgvector finds the closest items already in a story:
  similarity >= sim_auto_merge                  -> join that story ("auto")
  sim_ask_llm <= similarity < sim_auto_merge    -> ask the LLM judge ("llm")
  otherwise, or the judge says no                -> start a new story ("seed")
When the judge cannot be asked, the report starts alone and is judged again in a later cycle.

An outlet that reports one issue many times, by asking different people, gets one story too. Its
own headlines look alike by habit, so there the judge always decides, however close they are.

Design choice: when unsure we keep items apart. A duplicate story costs the reader a
scroll; a wrong merge puts false information under a real outlet's name.
"""

import logging
import time

from app import runtime
from app.db import session
from app.pipeline import prompts
from app.pipeline.embed import get_embedder
from app.pipeline.llm import AIUnavailable, ai_off_reason, call_json, out_of_models

log = logging.getLogger("zena.cluster")
MAX_CANDIDATES = 3
SAME_OUTLET_MIN = 0.35  # below this, two reports of one outlet share style rather than subject


RETRY_SECONDS = (20, 60)


def judge_same_story(a: dict, b: dict) -> bool | None:
    """Yes, no, or None when the AI cannot be asked now."""

    def block(tag: str, it: dict) -> str:
        return (
            f'<item id="{tag}" lang="{it["lang"]}" published="{it["published_at"]}">\n'
            f"{it['title']}\n{it['excerpt']}\n</item>"
        )

    user = f"Do these two items belong to the same story?\n{block('A', a)}\n{block('B', b)}"
    for pause in (*RETRY_SECONDS, None):
        try:
            out = call_json(
                "same_story", prompts.SAME_STORY_SYSTEM, user, prompts.SAME_STORY_SCHEMA
            )
            return bool(out and out["same_event"] and out["confidence"] != "low")
        except AIUnavailable:
            # A busy moment is worth waiting out. Switched off or used up for the day is not.
            if pause is None or ai_off_reason() or out_of_models():
                return None
            time.sleep(pause)


def _candidates(conn, item: dict, model: str, s: runtime.RuntimeSettings) -> list[dict]:
    """Closest already-grouped items, one per story."""
    rows = conn.execute(
        """SELECT i.id, i.title, i.excerpt, i.lang, i.published_at, si.story_id,
                  src.publisher = %(publisher)s AS same_outlet,
                  1 - (i.embedding <=> %(vec)s) AS sim
           FROM items i
           JOIN story_items si ON si.item_id = i.id
           JOIN sources src ON src.id = i.source_id
           WHERE i.embedding_model = %(model)s AND i.id <> %(id)s
             AND i.published_at BETWEEN %(at)s - make_interval(hours => %(hours)s)
                                    AND %(at)s + make_interval(hours => %(hours)s)
           ORDER BY i.embedding <=> %(vec)s
           LIMIT 20""",
        {
            "vec": item["embedding"],
            "id": item["id"],
            "publisher": item["publisher"],
            "model": model,
            "at": item["published_at"],
            "hours": s.cluster_window_hours,
        },
    ).fetchall()
    best: dict[int, dict] = {}
    for r in rows:
        floor = max(s.sim_ask_llm, SAME_OUTLET_MIN) if r["same_outlet"] else s.sim_ask_llm
        if r["sim"] >= floor:
            best.setdefault(r["story_id"], r)
    return list(best.values())[:MAX_CANDIDATES]


def _assign(item: dict, match: dict | None, method: str, undecided: bool) -> None:
    with session() as conn:
        # A report judged again already has a story of its own.
        old = conn.execute(
            "SELECT story_id FROM story_items WHERE item_id=%s", (item["id"],)
        ).fetchone()
        if old and not match:
            conn.execute(
                "UPDATE story_items SET undecided=%s WHERE item_id=%s", (undecided, item["id"])
            )
            return
        if old:
            conn.execute("DELETE FROM stories WHERE id=%s", (old["story_id"],))
        if match:
            story_id = match["story_id"]
            conn.execute(
                """UPDATE stories SET summary_status='pending',
                          updated_at=greatest(updated_at, %s) WHERE id=%s""",
                (item["published_at"], story_id),
            )
        else:
            story_id = conn.execute(
                "INSERT INTO stories (headline, updated_at) VALUES (%s, %s) RETURNING id",
                (item["title"], item["published_at"]),
            ).fetchone()["id"]
        conn.execute(
            """INSERT INTO story_items (story_id, item_id, similarity, method, undecided)
               VALUES (%s,%s,%s,%s,%s)""",
            (story_id, item["id"], match["sim"] if match else None, method, undecided),
        )


def _work(conn, model: str, limit: int) -> list[dict]:
    """New reports, and those still alone in their story because the AI could not be asked."""
    return conn.execute(
        """SELECT i.*, src.publisher, own.story_id AS own_story
           FROM items i JOIN sources src ON src.id = i.source_id
           LEFT JOIN story_items own ON own.item_id = i.id
           WHERE i.embedding_model = %s
             AND (own.item_id IS NULL
                  OR (own.undecided AND i.published_at > now() - interval '3 days'
                      AND NOT EXISTS (SELECT 1 FROM story_items x WHERE x.story_id = own.story_id
                                      AND x.item_id <> i.id)))
           ORDER BY own.item_id IS NOT NULL, i.published_at LIMIT %s""",
        (model, limit),
    ).fetchall()


def run_clustering(limit: int = 500) -> dict[str, int]:
    s = runtime.load()
    model = get_embedder().name
    stats = {"auto": 0, "llm": 0, "seed": 0}
    with session() as conn:
        work = _work(conn, model, limit)

    for item in work:
        if item["own_story"] and (ai_off_reason() or out_of_models()):
            break  # the rest was judged as far as possible before
        with session() as conn:
            alone = item["own_story"] is None or conn.execute(
                "SELECT count(*) = 1 AS yes FROM story_items WHERE story_id=%s",
                (item["own_story"],),
            ).fetchone()["yes"]
            candidates = _candidates(conn, item, model, s)
        if not alone:
            continue  # another report joined it a moment ago
        match, method, undecided = None, "seed", False
        for cand in candidates:  # best first; no transaction is open during LLM calls
            if cand["sim"] >= s.sim_auto_merge and not cand["same_outlet"]:
                match, method = cand, "auto"
            else:
                same = judge_same_story(item, cand)
                undecided = undecided or same is None
                if same:
                    match, method = cand, "llm"
            if match:
                break
        _assign(item, match, method, undecided and match is None)
        if item["own_story"] is None or match:
            stats[method] += 1

    log.info("clustering: %s", stats)
    return stats
