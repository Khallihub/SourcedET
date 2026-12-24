"""Ask the News: answer only from stored reports, with a source for every answer.

find close reports -> nothing close enough: say so -> answer with citations -> check it -> show.
Any doubt ends in "declined": the reader sees that we do not know, never a guess.
"""

import logging
import re

from app import runtime
from app.db import session
from app.ingest.normalize import detect_lang
from app.pipeline import prompts
from app.pipeline.embed import get_embedder
from app.pipeline.language import language_of, language_problem
from app.pipeline.llm import AIUnavailable, call_json
from app.pipeline.summarize import audit

log = logging.getLogger("zena.ask")
MAX_REPORTS = 8

# "What is the latest news?" names no subject, so it is close to no report. When only these words
# are left, and one of them asks for news, the answer comes from the day's main stories.
NEWS_WORDS = set(
    "news headline headlines latest happening happened new update updates stories "
    "ዜና ዜናዎች ዜናዎችን ዜናው አዲስ ወቅታዊ ትኩስ ተፈጠረ ተከሰተ".split()
)
FILLER_WORDS = set(
    "a about all an and any are at biggest brief can catch day did do ethiopia ethiopian ethiopias "
    "for from give going goes hello hi hot i important in is it know list main major me more "
    "morning most my now of on please recent right s should show some story summarise summarize "
    "summary tell that the there this to today todays tonight top up us want was week what whats "
    "which you your "
    "ሁሉንም ሰላም ሰሞኑን ሳምንት ምን ምንድን ምንድነው ምንድናቸው ሰበር ነው ናቸው ነገር ነገሮች አለ አሉ ንገረኝ ንገሪኝ "
    "አሳየኝ አሳውቀኝ እባክህ እባክሽ እባክዎ ኢትዮጵያ የኢትዮጵያ በኢትዮጵያ ስለ ስለኢትዮጵያ ዋና ዋናዋና ዋናው ዋነኛ የዛሬ የዛሬው ዛሬ "
    "ዛሬስ የቅርብ የቅርቡ ጊዜ አሁን የአሁኑ የሳምንቱ በዚህ የዚህ".split()
)


def asks_for_the_news(question: str) -> bool:
    words = set(re.findall(r"\w+", question.casefold().replace("’", "").replace("'", "")))
    return bool(words & NEWS_WORDS) and words <= NEWS_WORDS | FILLER_WORDS


def main_stories() -> list[dict]:
    """The last day's stories, those most outlets carried first, with one report from each."""
    with session() as conn:
        return conn.execute(
            """SELECT * FROM (
                   SELECT DISTINCT ON (st.id) i.id, i.title, i.excerpt, i.url, i.lang,
                          i.published_at, src.publisher AS source_name, st.id AS story_id,
                          st.updated_at,
                          (SELECT count(DISTINCT s2.publisher) FROM story_items x
                           JOIN items i2 ON i2.id = x.item_id
                           JOIN sources s2 ON s2.id = i2.source_id
                           WHERE x.story_id = st.id) AS outlets
                   FROM stories st
                   JOIN story_items si ON si.story_id = st.id
                   JOIN items i ON i.id = si.item_id
                   JOIN sources src ON src.id = i.source_id
                   WHERE st.is_news AND NOT st.hidden
                     AND st.updated_at > now() - interval '1 day'
                   ORDER BY st.id, length(i.excerpt) DESC, i.id
               ) one_each ORDER BY outlets DESC, updated_at DESC, story_id DESC LIMIT %s""",
            (MAX_REPORTS,),
        ).fetchall()


def find_reports(
    question: str, floor: float, days: int, story_id: int | None = None
) -> list[dict]:
    """The closest reports. Inside one chosen story every report counts, however close it is."""
    emb = get_embedder()
    vec = emb.embed([question], [detect_lang(question)])[0]
    with session() as conn:
        return conn.execute(
            """SELECT * FROM (
                   SELECT i.id, i.title, i.excerpt, i.url, i.lang, i.published_at,
                          src.publisher AS source_name, si.story_id,
                          1 - (i.embedding <=> %(vec)s) AS sim
                   FROM items i
                   JOIN sources src ON src.id = i.source_id
                   JOIN story_items si ON si.item_id = i.id
                   JOIN stories st ON st.id = si.story_id
                   WHERE i.embedding_model = %(model)s AND st.is_news AND NOT st.hidden
                     AND i.published_at > now() - make_interval(days => %(days)s)
                     AND (%(story)s::bigint IS NULL OR st.id = %(story)s)
               ) near WHERE sim >= %(floor)s ORDER BY sim DESC LIMIT %(limit)s""",
            {
                "vec": vec,
                "model": emb.name,
                "days": days,
                "floor": floor if story_id is None else -1,
                "story": story_id,
                "limit": MAX_REPORTS,
            },
        ).fetchall()


def _sources(reports: list[dict]) -> list[dict]:
    return [
        {
            "item_id": r["id"],
            "story_id": r["story_id"],
            "title": r["title"],
            "url": r["url"],
            "source": r["source_name"],
            "published_at": r["published_at"],
        }
        for r in reports
    ]


def answer(question: str, story_id: int | None = None) -> dict:
    """{"status": answered | declined | unavailable, "answer": str | None, "citations": [...]}"""
    s = runtime.load()
    declined = {"status": "declined", "answer": None, "citations": []}
    if not s.ask_enabled:
        return {**declined, "status": "unavailable"}
    if story_id is None and asks_for_the_news(question):
        reports = main_stories()
    else:
        reports = find_reports(question, s.ask_min_similarity, s.story_max_age_days, story_id)
    if not reports:
        return declined

    source_block = prompts.render_items(reports)
    lang = language_of(question)
    user = (
        f"{source_block}\n\n<question>{prompts.escape(question)}</question>\n\n"
        f"Write the answer in {prompts.LANGUAGE_NAMES[lang]}, whatever language the reports use."
    )
    try:
        for _ in range(2):  # a wrong language is a slip, and a second try usually gets it right
            draft = call_json("ask", prompts.ASK_SYSTEM, user, prompts.ASK_SCHEMA, wait=False)
            if draft is None or not draft["answerable"]:
                return declined
            problem = language_problem(draft["answer"], lang, f"{source_block} {question}")
            if not problem:
                break
            audit("ask", None, {"problem": problem, "draft": draft}, "declined")
        else:
            return declined
        by_id = {r["id"]: r for r in reports}
        cited = [by_id[i] for i in dict.fromkeys(draft["cited_item_ids"]) if i in by_id]
        used = set(draft["cited_item_ids"])
        # Every number in the answer must lead to a source we show.
        if not used or not used <= set(by_id) or not prompts.marked_ids(draft["answer"]) <= used:
            audit("ask", None, {"problem": "bad citations", "draft": draft}, "declined")
            return declined
        # Checked against the cited reports only, so the sources shown must carry the answer.
        check = call_json(
            "faithfulness",
            prompts.ASK_CHECK_SYSTEM,
            f"{prompts.render_items(cited)}\n\n<answer>{prompts.escape(draft['answer'])}</answer>",
            prompts.FAITHFULNESS_SCHEMA,
            wait=False,
        )
    except AIUnavailable as exc:
        log.info("ask is unavailable: %s", exc)
        return {**declined, "status": "unavailable"}
    if check is None:
        return declined
    if not check["faithful"] or check["unsupported_claims"]:
        issue = {"unsupported_claims": check["unsupported_claims"], "draft": draft}
        audit("ask", None, issue, "declined")
        return declined
    return {"status": "answered", "answer": draft["answer"], "citations": _sources(cited)}
