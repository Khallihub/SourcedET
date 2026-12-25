"""How positive or negative the coverage of a story is, and which reports use loaded words.

the reports of one story -> AI names the subject and reads each report's tone towards it
-> a second AI reads them again without seeing the first answer -> only what both say counts.

A label on an outlet must be something a reader can check: every tone that is not neutral, and every
loaded wording, comes with words copied from the report. Plain code looks them up there.
We hold a headline and an excerpt of each report, so this is about those, never the whole article.
"""

import logging
import re
from concurrent.futures import ThreadPoolExecutor

from psycopg.types.json import Jsonb

from app import runtime
from app.db import session
from app.pipeline import prompts
from app.pipeline.language import language_problem
from app.pipeline.llm import AIUnavailable, ai_off_reason, call_json
from app.pipeline.summarize import MAX_ITEMS_PER_STORY, WORKERS, story_items

log = logging.getLogger("zena.tone")
STORIES_PER_CYCLE = 10
MIN_OUTLETS = 2  # percentages of one outlet's report would say nothing
MIN_QUOTE = 3  # characters


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", " ", text).casefold().strip()


def _said(quote: str, item: dict) -> bool:
    """Are these words really in the report? Punctuation and spacing may differ."""
    words = _plain(quote)
    text = f" {_plain(item['title'])} | {_plain(item['excerpt'])} "
    return len(words) >= MIN_QUOTE and f" {words} " in text


def _by_item(answer: dict, items: list[dict]) -> dict[int, dict]:
    known = {it["id"] for it in items}
    return {r["item_id"]: r for r in answer["reports"] if r["item_id"] in known}


def read_tone(items: list[dict]) -> dict:
    """{"subject_en", "subject_am", "reports": [{"item_id", "tone", "quote", "loaded"}]}.
    tone is None where the two readings differ. No reports when nothing can be said."""
    nothing = {"reports": []}
    block = prompts.render_items(items)
    first = call_json("tone", prompts.TONE_SYSTEM, block, prompts.TONE_SCHEMA)
    if first is None:
        return nothing
    subject = {lang: first[f"subject_{lang}"].strip() for lang in ("en", "am")}
    if not all(s and not language_problem(s, lang, block) for lang, s in subject.items()):
        return nothing
    # The other order, so that a habit of reading the first report as the normal one shows up.
    again = call_json(
        "tone_check", prompts.TONE_SYSTEM,
        f"<subject>{prompts.escape(subject['en'])}</subject>\n"
        f"{prompts.render_items(items[::-1])}",
        prompts.TONE_SCHEMA,
    )
    if again is None:
        return nothing
    one, two = _by_item(first, items), _by_item(again, items)
    reports = []
    for it in items:
        a, b = one.get(it["id"]), two.get(it["id"])
        if not a or not b:
            continue
        tone, quote = a["tone"], ""
        if tone != b["tone"]:
            tone = None
        elif tone != "neutral":
            quote = next((r["quote"].strip() for r in (a, b) if _said(r["quote"], it)), "")
            tone = tone if quote else None  # no words to show for it, so it is not claimed
        # Both must find loaded words, though each may pick another example.
        loaded = [r["loaded"].strip() for r in (a, b) if _said(r["loaded"], it)]
        reports.append({"item_id": it["id"], "tone": tone, "quote": quote,
                        "loaded": loaded[0] if len(loaded) == 2 else ""})
    return {"subject_en": subject["en"], "subject_am": subject["am"], "reports": reports}


def _process(story: dict) -> str:
    with session() as conn:
        items = story_items(conn, story["id"])
    try:
        tone = read_tone(items)
    except AIUnavailable:
        return "pending"
    with session() as conn:  # a report that joined meanwhile leaves it for the next cycle
        conn.execute(
            """UPDATE stories SET tone=%s WHERE id=%s AND %s =
                   (SELECT least(count(*), %s) FROM story_items WHERE story_id=%s)""",
            (Jsonb(tone), story["id"], len(items), MAX_ITEMS_PER_STORY, story["id"]),
        )
    return "ok" if tone["reports"] else "empty"


def run_tone() -> dict[str, int]:
    stats = {"ok": 0, "empty": 0, "pending": 0}
    s = runtime.load()
    if ai_off_reason() or not s.show_tone:
        return stats
    with session() as conn:
        work = conn.execute(
            """SELECT st.id FROM stories st JOIN story_items si ON si.story_id=st.id
               JOIN items i ON i.id=si.item_id JOIN sources src ON src.id=i.source_id
               WHERE st.tone IS NULL AND st.is_news AND NOT st.hidden
                 AND st.summary_status <> 'pending'
                 AND st.updated_at > now() - make_interval(days => %s)
               GROUP BY st.id HAVING count(DISTINCT src.publisher) >= %s
               ORDER BY st.updated_at DESC LIMIT %s""",
            (s.story_max_age_days, MIN_OUTLETS, STORIES_PER_CYCLE),
        ).fetchall()
    with ThreadPoolExecutor(WORKERS) as pool:
        for status in pool.map(_process, work):
            stats[status] += 1
    log.info("tone: %s", stats)
    return stats
