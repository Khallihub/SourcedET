"""Ask the News: answer only from stored reports, with a source for every answer.

find close reports -> nothing close enough: say so -> answer with citations -> check it -> show.
Any doubt ends in "declined": the reader sees that we do not know, never a guess.
"""

import logging

from app import runtime
from app.db import session
from app.ingest.normalize import detect_lang
from app.pipeline import prompts
from app.pipeline.embed import get_embedder
from app.pipeline.llm import AIUnavailable, call_json
from app.pipeline.summarize import audit

log = logging.getLogger("zena.ask")
MAX_REPORTS = 8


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
    reports = find_reports(question, s.ask_min_similarity, s.story_max_age_days, story_id)
    if not reports:
        return declined

    source_block = prompts.render_items(reports)
    user = f"{source_block}\n\n<question>{prompts.escape(question)}</question>"
    try:
        draft = call_json("ask", prompts.ASK_SYSTEM, user, prompts.ASK_SCHEMA, wait=False)
        if draft is None or not draft["answerable"]:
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
