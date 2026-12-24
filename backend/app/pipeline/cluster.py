"""Group items that report the same event into stories. Owned by Role 2.

For each unclustered item (oldest first):
  best similarity to any recent clustered item >= sim_auto_merge  -> join that story ("auto")
  sim_ask_llm <= best < sim_auto_merge                             -> ask LLM judge ("llm")
  otherwise, or judge says no / is unavailable                     -> start a new story ("seed")

Design choice: when unsure we keep items apart. A duplicate story costs the reader a
scroll; a wrong merge puts false information under a real outlet's name.
"""

import logging
from datetime import UTC, datetime, timedelta

from app.config import get_settings
from app.db import session
from app.pipeline import prompts
from app.pipeline.embed import similarity_matrix
from app.pipeline.llm import call_json

log = logging.getLogger("zena.cluster")


def _text(row) -> str:
    return f"{row['title']} {row['excerpt']}"


def judge_same_story(a, b) -> bool:
    user = (
        "Do these two items report the same event?\n"
        f'<item id="A" lang="{a["lang"]}" published="{a["published_at"]}">'
        f"{a['title']}\n{a['excerpt']}</item>\n"
        f'<item id="B" lang="{b["lang"]}" published="{b["published_at"]}">'
        f"{b['title']}\n{b['excerpt']}</item>"
    )
    out = call_json(
        "same_story", prompts.SAME_STORY_SYSTEM, user, prompts.SAME_STORY_SCHEMA, max_tokens=1000
    )
    if out is None:
        return False  # AI unavailable -> don't merge
    return bool(out["same_event"]) and out["confidence"] != "low"


def run_clustering(limit: int = 300) -> dict[str, int]:
    s = get_settings()
    since = (datetime.now(UTC) - timedelta(hours=s.cluster_window_hours)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    stats = {"auto": 0, "llm": 0, "seed": 0}

    with session() as conn:
        new_items = conn.execute(
            "SELECT * FROM items WHERE clustered=0 ORDER BY published_at LIMIT ?", (limit,)
        ).fetchall()
        if not new_items:
            return stats
        existing = conn.execute(
            """SELECT i.*, si.story_id FROM items i JOIN story_items si ON si.item_id=i.id
               WHERE i.published_at >= ?""",
            (since,),
        ).fetchall()

    # Candidate pool: recent clustered items, plus new items as they get assigned.
    pool = [dict(r) for r in existing]
    new = [dict(r) for r in new_items]
    sims = similarity_matrix([_text(r) for r in pool + new])
    offset = len(pool)

    with session() as conn:
        for n_idx, item in enumerate(new):
            row = offset + n_idx
            best_sim, best = 0.0, None
            # pool[k] is row k of `sims`: existing items first, then new items in order.
            for p_idx, cand in enumerate(pool):
                if cand["source_id"] == item["source_id"]:
                    continue  # one outlet rarely reports the same event twice
                sim = float(sims[row, p_idx])
                if sim > best_sim:
                    best_sim, best = sim, cand

            story_id, method = None, "seed"
            if best is not None and best_sim >= s.sim_auto_merge:
                story_id, method = best["story_id"], "auto"
            elif best is not None and best_sim >= s.sim_ask_llm and judge_same_story(item, best):
                story_id, method = best["story_id"], "llm"

            if story_id is None:
                cur = conn.execute("INSERT INTO stories (headline) VALUES (?)", (item["title"],))
                story_id = cur.lastrowid
            else:
                conn.execute(
                    """UPDATE stories SET summary_status='pending',
                       updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?""",
                    (story_id,),
                )
            conn.execute(
                "INSERT INTO story_items (story_id, item_id, similarity, method) VALUES (?,?,?,?)",
                (story_id, item["id"], best_sim if method != "seed" else None, method),
            )
            conn.execute("UPDATE items SET clustered=1 WHERE id=?", (item["id"],))
            stats[method] += 1
            pool.append({**item, "story_id": story_id})

    log.info("clustering: %s", stats)
    return stats
