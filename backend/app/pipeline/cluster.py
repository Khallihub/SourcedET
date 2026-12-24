"""Group items that report the same event into stories.

For each new item (oldest first), pgvector finds the closest items already in a story:
  similarity >= sim_auto_merge                  -> join that story ("auto")
  sim_ask_llm <= similarity < sim_auto_merge    -> ask the LLM judge ("llm")
  otherwise, or the judge says no / is offline  -> start a new story ("seed")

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
from app.pipeline.llm import AIUnavailable, ai_off_reason, call_json

log = logging.getLogger("zena.cluster")
MAX_CANDIDATES = 3
SAME_OUTLET_MIN = 0.35  # below this, two reports of one outlet share style rather than subject


RETRY_SECONDS = (20, 60)


def judge_same_story(a: dict, b: dict) -> bool:
    def block(tag: str, it: dict) -> str:
        return (
            f'<item id="{tag}" lang="{it["lang"]}" published="{it["published_at"]}">\n'
            f"{it['title']}\n{it['excerpt']}\n</item>"
        )

    user = f"Do these two items belong to the same story?\n{block('A', a)}\n{block('B', b)}"
    out = None
    for pause in (*RETRY_SECONDS, None):
        try:
            out = call_json(
                "same_story", prompts.SAME_STORY_SYSTEM, user, prompts.SAME_STORY_SCHEMA
            )
            break
        except AIUnavailable:
            # A "no" here is final, so a busy moment is worth waiting out. Switched off is not.
            if pause is None or ai_off_reason():
                return False
            time.sleep(pause)
    return bool(out and out["same_event"] and out["confidence"] != "low")


def _candidates(conn, item: dict, model: str, s: runtime.RuntimeSettings) -> list[dict]:
    """Closest already-grouped items, one per story."""
    rows = conn.execute(
        """SELECT i.id, i.title, i.excerpt, i.lang, i.published_at, si.story_id,
                  src.publisher = %(publisher)s AS same_outlet,
                  1 - (i.embedding <=> %(vec)s) AS sim
           FROM items i
           JOIN story_items si ON si.item_id = i.id
           JOIN sources src ON src.id = i.source_id
           WHERE i.embedding_model = %(model)s
             AND i.published_at BETWEEN %(at)s - make_interval(hours => %(hours)s)
                                    AND %(at)s + make_interval(hours => %(hours)s)
           ORDER BY i.embedding <=> %(vec)s
           LIMIT 20""",
        {
            "vec": item["embedding"],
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


def _assign(item: dict, match: dict | None, method: str) -> None:
    with session() as conn:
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
            "INSERT INTO story_items (story_id, item_id, similarity, method) VALUES (%s,%s,%s,%s)",
            (story_id, item["id"], match["sim"] if match else None, method),
        )


def run_clustering(limit: int = 500) -> dict[str, int]:
    s = runtime.load()
    model = get_embedder().name
    stats = {"auto": 0, "llm": 0, "seed": 0}
    with session() as conn:
        new_items = conn.execute(
            """SELECT i.*, src.publisher FROM items i JOIN sources src ON src.id = i.source_id
               WHERE i.embedding_model = %s
                 AND NOT EXISTS (SELECT 1 FROM story_items si WHERE si.item_id = i.id)
               ORDER BY i.published_at LIMIT %s""",
            (model, limit),
        ).fetchall()

    for item in new_items:
        with session() as conn:
            candidates = _candidates(conn, item, model, s)
        match, method = None, "seed"
        for cand in candidates:  # best first; no transaction is open during LLM calls
            if cand["sim"] >= s.sim_auto_merge and not cand["same_outlet"]:
                match, method = cand, "auto"
            elif judge_same_story(item, cand):
                match, method = cand, "llm"
            if match:
                break
        _assign(item, match, method)
        stats[method] += 1

    log.info("clustering: %s", stats)
    return stats
