"""Summarise stories, then check each summary against its sources.

Brief rule: "A summary must not add anything the article did not say."
So: generate -> separate faithfulness check -> publish only if it passes.
A rejected draft is logged to ai_audit_events and written once more, knowing what was wrong. If that
fails too, the story keeps its original headline.
If the AI is offline the story stays 'pending' and is tried again next cycle.
"""

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from html import escape

from psycopg.types.json import Jsonb

from app import runtime
from app.db import session
from app.pipeline import prompts
from app.pipeline.language import language_problem
from app.pipeline.llm import AIUnavailable, ai_off_reason, call_json

log = logging.getLogger("zena.summarize")
MAX_ITEMS_PER_STORY = 12
VIEWS_AGAIN_HOURS = 6
WORKERS = 4


def _story_items(conn, story_id: int) -> list[dict]:
    return conn.execute(
        """SELECT * FROM (
               SELECT i.id, i.title, i.excerpt, i.lang, i.published_at, s.publisher AS source_name
               FROM story_items si JOIN items i ON i.id=si.item_id
               JOIN sources s ON s.id=i.source_id
               WHERE si.story_id=%s  -- every outlet's first report before anyone's second
               ORDER BY row_number() OVER (PARTITION BY s.publisher ORDER BY i.published_at, i.id),
                        i.published_at
               LIMIT %s) chosen
           ORDER BY published_at""",
        (story_id, MAX_ITEMS_PER_STORY),
    ).fetchall()


def audit(stage: str, story_id: int | None, issue: dict, fallback: str = "headline") -> None:
    log.info("%s rejected story %s: %s", stage, story_id, issue)
    with session() as conn:
        conn.execute(
            """INSERT INTO ai_audit_events (stage, story_id, issue, fallback_used, prompt_version)
               VALUES (%s,%s,%s,%s,%s)""",
            (stage, story_id, Jsonb(issue), fallback, prompts.PROMPT_VERSION),
        )


def wrong_language(texts: dict, material: str) -> str | None:
    """The first text that is not in the language its name ends with."""
    for name in ("title_en", "title_am", "summary_en", "summary_am", "differs_en", "differs_am"):
        if problem := language_problem(texts[name] or "", name[-2:], material):
            return f"{name} {problem}"
    return None


def _usable_coverage(lines: list[dict], outlets: dict[int, str], material: str) -> list[dict]:
    """One line per outlet, in both languages. A bad line is dropped, not the whole summary."""
    first = {}
    for line in lines:
        texts = {"en": line["focus_en"].strip(), "am": line["focus_am"].strip()}
        if line["item_id"] in outlets and all(
            text and not language_problem(text, lang, material) for lang, text in texts.items()
        ):
            first.setdefault(outlets[line["item_id"]], line)
    return list(first.values()) if len(first) > 1 else []  # one outlet alone shows no contrast


def _problem(draft: dict, items: list[dict], source_block: str) -> tuple[str, dict, str] | None:
    """What is wrong with a draft: the stage that found it, what to log, and what to tell the
    writer. None when it may be shown. Also empties a "difference" that is not a real one, and
    drops the coverage lines that do not hold."""
    if problem := wrong_language(draft, source_block):
        return "summarize", {"problem": problem}, (
            "Write every _en field fully in English and every _am field fully in Amharic, "
            "with no words from other languages."
        )
    outlets = {it["id"]: it["source_name"] for it in items}
    differs = prompts.marked_ids(draft["differs_en"], draft["differs_am"])
    used = prompts.marked_ids(draft["summary_en"], draft["summary_am"]) | differs
    if not draft["cited_item_ids"] or not used | set(draft["cited_item_ids"]) <= set(outlets):
        return "summarize", {"problem": "bad citations"}, "Cite only the ids of the items above."
    # A difference needs two outlets, and must be readable in both languages.
    if len({outlets[i] for i in differs}) < 2 or not (draft["differs_en"] and draft["differs_am"]):
        draft.update(differs_en="", differs_am="")
    draft["coverage"] = _usable_coverage(draft["coverage"], outlets, source_block)
    coverage = "\n".join(
        f'<line item_id="{c["item_id"]}">{escape(c["focus_en"])}\n{escape(c["focus_am"])}</line>'
        for c in draft["coverage"]
    )

    check = call_json(
        "faithfulness",
        prompts.FAITHFULNESS_SYSTEM,
        f"{source_block}\n\n<title_en>{draft['title_en']}</title_en>\n"
        f"<title_am>{draft['title_am']}</title_am>\n<summary_en>{draft['summary_en']}</summary_en>\n"
        f"<summary_am>{draft['summary_am']}</summary_am>\n"
        f"<differs_en>{draft['differs_en']}</differs_en>\n"
        f"<differs_am>{draft['differs_am']}</differs_am>\n<coverage>{coverage}</coverage>",
        prompts.FAITHFULNESS_SCHEMA,
    )
    if check is None:
        return "faithfulness", {"problem": "the check gave no usable answer"}, ""
    if check["faithful"] and not check["unsupported_claims"]:
        right = [c for c in draft["coverage"] if c["item_id"] not in check["wrong_coverage"]]
        draft["coverage"] = right if len(right) > 1 else []
        return None
    claims = check["unsupported_claims"]
    return "faithfulness", {"unsupported_claims": claims}, (
        "A fact checker rejected an earlier draft for the claims below. Write a new one without "
        "them. Leave out any detail you are not sure of; shorter is fine.\n"
        f"<rejected_claims>{escape(json.dumps(claims, ensure_ascii=False))}"
        "</rejected_claims>"
    )


def summarize_story(items: list[dict], story_id: int | None = None) -> dict | None:
    """A checked summary, or None if it must not be shown. Raises AIUnavailable when offline."""
    source_block = prompts.render_items(items)
    advice = ""
    for fallback in ("second try", "headline"):  # the second draft must pass the same checks
        draft = call_json(
            "summarize",
            prompts.SUMMARIZE_SYSTEM,
            f"Summarise this story.\n\n{source_block}\n\n{advice}".rstrip(),
            prompts.SUMMARIZE_SCHEMA,
        )
        if draft is None:
            return None
        if not draft["is_news"]:
            return draft  # hidden from the feed, so there is nothing to check
        problem = _problem(draft, items, source_block)
        if not problem:
            return draft
        stage, issue, advice = problem
        audit(stage, story_id, {**issue, "draft": draft}, fallback)
    return None


def _process(story: dict) -> str:
    with session() as conn:
        items = _story_items(conn, story["id"])
    try:
        result = summarize_story(items, story["id"])
    except AIUnavailable:
        return "pending"
    values = {
        "id": story["id"],
        "n": len(items),
        "status": "ok" if result else "fallback",
        "title_en": result["title_en"] if result else None,
        "title_am": result["title_am"] if result else None,
        "en": result["summary_en"] if result else None,
        "am": result["summary_am"] if result else None,
        "differs_en": (result["differs_en"] or None) if result else None,
        "differs_am": (result["differs_am"] or None) if result else None,
        "coverage": Jsonb([{"item_id": c["item_id"], "en": c["focus_en"], "am": c["focus_am"]}
                           for c in result["coverage"]]) if result else None,
        "topic": result["topic"] if result else None,
        "is_news": result["is_news"] if result else True,
        "disputed": bool(result and result["is_news"] and result["disputed"]),
        "search_en": (result["search_en"].strip() or None) if result else None,
        "search_am": (result["search_am"].strip() or None) if result else None,
        "max": MAX_ITEMS_PER_STORY,
        "again": VIEWS_AGAIN_HOURS,
    }
    with session() as conn:
        # If an item joined while we were writing, leave it pending for the next cycle.
        conn.execute(
            """UPDATE stories SET title_en=%(title_en)s, title_am=%(title_am)s,
                      summary_en=%(en)s, summary_am=%(am)s, topic=%(topic)s,
                      differs_en=%(differs_en)s, differs_am=%(differs_am)s,
                      coverage=%(coverage)s, is_news=%(is_news)s, summary_status=%(status)s,
                      search_en=coalesce(%(search_en)s, search_en),
                      search_am=coalesce(%(search_am)s, search_am),
                      views_status = CASE
                          WHEN views_forced OR (%(disputed)s AND (views_at IS NULL
                               OR views_at < now() - make_interval(hours => %(again)s)))
                          THEN 'pending' ELSE views_status END
               WHERE id=%(id)s AND %(n)s =
                   (SELECT least(count(*), %(max)s) FROM story_items WHERE story_id=%(id)s)""",
            values,
        )
    return values["status"]


def run_summaries() -> dict[str, int]:
    stats = {"ok": 0, "fallback": 0, "pending": 0}
    if reason := ai_off_reason():
        log.info("no summaries this time: %s", reason)
        return stats
    s = runtime.load()
    with session() as conn:
        # Stories several outlets carry come first: they gain the most from a summary.
        work = conn.execute(
            """SELECT st.id FROM stories st JOIN story_items si ON si.story_id=st.id
               WHERE st.summary_status='pending' AND NOT st.hidden
                 AND st.updated_at > now() - make_interval(days => %s)
               GROUP BY st.id ORDER BY count(*) DESC, st.updated_at DESC LIMIT %s""",
            (s.story_max_age_days, s.summaries_per_cycle),
        ).fetchall()
    with ThreadPoolExecutor(WORKERS) as pool:
        for status in pool.map(_process, work):
            stats[status] += 1
    log.info("summaries: %s", stats)
    return stats
