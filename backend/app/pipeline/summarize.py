"""Summarise stories, then check the summary against its sources. Owned by Role 2.

Brief rule: "A summary must not add anything the article did not say."
So: generate -> independent faithfulness check -> publish only if it passes.
If either step fails, the story shows its original headline (summary_status='fallback').
Every caught unsupported claim is appended to evals/faithfulness_log.jsonl —
that file is raw material for the AI-use log ("a mistake the AI made and how we caught it").
"""

import json
import logging
from datetime import UTC, datetime

from app.config import BACKEND_DIR
from app.db import session
from app.pipeline import prompts
from app.pipeline.llm import ai_enabled, call_json

log = logging.getLogger("zena.summarize")
FAITH_LOG = BACKEND_DIR / "evals" / "faithfulness_log.jsonl"
MAX_ITEMS_PER_STORY = 8


def _story_items(conn, story_id: int) -> list[dict]:
    rows = conn.execute(
        """SELECT i.id, i.title, i.excerpt, i.lang, i.published_at, s.name AS source_name
           FROM story_items si JOIN items i ON i.id=si.item_id JOIN sources s ON s.id=i.source_id
           WHERE si.story_id=? ORDER BY i.published_at LIMIT ?""",
        (story_id, MAX_ITEMS_PER_STORY),
    ).fetchall()
    return [dict(r) for r in rows]


def summarize_story(items: list[dict]) -> dict | None:
    source_block = prompts.render_items(items)
    draft = call_json(
        "summarize",
        prompts.SUMMARIZE_SYSTEM,
        f"Summarise this story.\n\n{source_block}",
        prompts.SUMMARIZE_SCHEMA,
    )
    if draft is None:
        return None

    valid_ids = {it["id"] for it in items}
    draft["cited_item_ids"] = [i for i in draft["cited_item_ids"] if i in valid_ids]
    if not draft["cited_item_ids"]:
        return None  # a summary that cites nothing we hold is not publishable

    check = call_json(
        "faithfulness",
        prompts.FAITHFULNESS_SYSTEM,
        f"{source_block}\n\n<summary_en>{draft['summary_en']}</summary_en>\n"
        f"<summary_am>{draft['summary_am']}</summary_am>",
        prompts.FAITHFULNESS_SCHEMA,
        max_tokens=2000,
    )
    if check is None:
        return None
    if not check["faithful"]:
        _record_unfaithful(items, draft, check["unsupported_claims"])
        return None
    return draft


def _record_unfaithful(items: list[dict], draft: dict, claims: list[str]) -> None:
    FAITH_LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "at": datetime.now(UTC).isoformat(),
        "prompt_version": prompts.PROMPT_VERSION,
        "item_ids": [it["id"] for it in items],
        "summary_en": draft["summary_en"],
        "summary_am": draft["summary_am"],
        "unsupported_claims": claims,
    }
    with FAITH_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    log.info("faithfulness check rejected a summary: %s", claims)


def run_summaries(limit: int = 20) -> dict[str, int]:
    stats = {"ok": 0, "fallback": 0}
    with session() as conn:
        pending = conn.execute(
            "SELECT id FROM stories WHERE summary_status='pending' ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        work = [(r["id"], _story_items(conn, r["id"])) for r in pending]

    for story_id, items in work:
        result = summarize_story(items) if ai_enabled() and items else None
        with session() as conn:
            if result:
                conn.execute(
                    """UPDATE stories SET summary=?, summary_am=?, topic=?, summary_status='ok'
                       WHERE id=?""",
                    (result["summary_en"], result["summary_am"], result["topic"], story_id),
                )
                stats["ok"] += 1
            else:
                conn.execute(
                    "UPDATE stories SET summary=NULL, summary_am=NULL, summary_status='fallback' "
                    "WHERE id=?",
                    (story_id,),
                )
                stats["fallback"] += 1
    log.info("summaries: %s", stats)
    return stats
