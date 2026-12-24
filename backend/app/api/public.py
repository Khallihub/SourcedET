"""Endpoints for the Mini App. Reading is open to everyone; preferences and Ask the News
need a verified Telegram user."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, StringConstraints

from app import runtime
from app.api.auth import TelegramUser
from app.db import session
from app.pipeline import ask as ask_news
from app.pipeline.prompts import TOPICS

router = APIRouter(prefix="/api/v1")

# A source is stale when its last try failed or it has not been read for over an hour.
STALE = """(s.enabled AND (s.status = 'error' OR s.last_ok_at < now()
           - greatest(interval '1 hour', make_interval(mins => 3 * s.fetch_minutes))))"""


@router.get("/config")
def app_config():
    s = runtime.load()
    return {"topics": s.topics, "ask_enabled": s.ask_enabled}


@router.get("/health/sources")
def source_health():
    with session() as conn:
        return conn.execute(
            f"""SELECT s.publisher, s.name, s.type, s.last_ok_at, coalesce({STALE}, false) AS stale
                FROM sources s WHERE s.enabled ORDER BY s.name, s.type"""
        ).fetchall()


def _parse_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        at, story_id = cursor.split("|")
        return datetime.fromisoformat(at), int(story_id)
    except ValueError as exc:
        raise HTTPException(422, "bad cursor") from exc


@router.get("/feed")
def feed(
    topics: Annotated[str, Query(description="comma-separated topic keys")] = "",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
):
    where = [
        "st.is_news",
        "NOT st.hidden",
        "st.updated_at > now() - make_interval(days => %(days)s)",
    ]
    args: dict = {"limit": limit + 1, "days": runtime.load().story_max_age_days}
    if wanted := [t for t in topics.split(",") if t]:
        where.append("st.topic = ANY(%(topics)s)")
        args["topics"] = wanted
    if cursor:
        where.append("(st.updated_at, st.id) < (%(at)s, %(id)s)")
        args["at"], args["id"] = _parse_cursor(cursor)
    # Cards show the summary without its [12] source marks; the story page has the numbers.
    select = f"""
        SELECT st.id, st.headline, st.title_en, st.title_am,
               regexp_replace(st.summary_en, '\\s*\\[\\d+\\]', '', 'g') AS summary_en,
               regexp_replace(st.summary_am, '\\s*\\[\\d+\\]', '', 'g') AS summary_am,
               st.summary_status, st.topic, st.updated_at, src.sources, src.langs
        FROM stories st
        CROSS JOIN LATERAL (
            SELECT json_agg(json_build_object('publisher', publisher, 'url', url)
                            ORDER BY published_at) AS sources,
                   array_agg(DISTINCT lang) AS langs
            FROM (SELECT DISTINCT ON (s.publisher) s.publisher, i.url, i.lang, i.published_at
                  FROM story_items si JOIN items i ON i.id = si.item_id
                  JOIN sources s ON s.id = i.source_id
                  WHERE si.story_id = st.id ORDER BY s.publisher, i.published_at) one_each
        ) src
        WHERE {" AND ".join(where)}"""
    with session() as conn:
        rows = conn.execute(
            f"{select} ORDER BY st.updated_at DESC, st.id DESC LIMIT %(limit)s", args
        ).fetchall()
        # The top story is the one most outlets carried in the last day. One outlet is not enough.
        top = None if cursor else conn.execute(
            f"""{select} AND st.updated_at > now() - interval '1 day'
                AND json_array_length(src.sources) > 1
                ORDER BY json_array_length(src.sources) DESC, st.updated_at DESC LIMIT 1""",
            args,
        ).fetchone()
        stale = conn.execute(
            f"""SELECT s.publisher FROM sources s WHERE s.enabled GROUP BY s.publisher
                HAVING bool_and({STALE}) ORDER BY 1"""
        ).fetchall()
    more, rows = len(rows) > limit, rows[:limit]
    # The id breaks ties: many posts share a timestamp.
    next_cursor = f"{rows[-1]['updated_at'].isoformat()}|{rows[-1]['id']}" if more else None
    return {
        "top": top,
        "stories": rows,
        "next_cursor": next_cursor,
        "stale_publishers": [r["publisher"] for r in stale],
    }


@router.get("/clusters/{story_id}")
def cluster(story_id: int):
    with session() as conn:
        story = conn.execute(
            """SELECT id, headline, title_en, title_am, summary_en, summary_am, summary_status,
                      differs_en, differs_am, topic, updated_at
               FROM stories WHERE id=%s AND is_news AND NOT hidden""",
            (story_id,),
        ).fetchone()
        if not story:
            raise HTTPException(404, "story not found")
        items = conn.execute(
            f"""SELECT i.id, i.title, i.excerpt, i.url, i.lang, i.published_at,
                       s.publisher AS source, s.type AS via, coalesce({STALE}, false) AS stale
                FROM story_items si JOIN items i ON i.id=si.item_id
                JOIN sources s ON s.id=i.source_id
                WHERE si.story_id=%s ORDER BY i.published_at""",
            (story_id,),
        ).fetchall()
    return {**story, "items": items}


class Preferences(BaseModel):
    language: Literal["am", "en"] = "am"
    topics: list[Literal[tuple(TOPICS)]] = []


def _read_preferences(user_id: int) -> Preferences:
    with session() as conn:
        row = conn.execute(
            "SELECT language, topics FROM user_preferences WHERE telegram_user_id=%s", (user_id,)
        ).fetchone()
    return Preferences(**row) if row else Preferences()


@router.post("/auth/telegram")
def auth_telegram(user: TelegramUser):
    return {
        "user": {"id": user["id"], "first_name": user.get("first_name", "")},
        "preferences": _read_preferences(user["id"]),
    }


@router.get("/preferences")
def get_preferences(user: TelegramUser) -> Preferences:
    return _read_preferences(user["id"])


@router.put("/preferences")
def put_preferences(body: Preferences, user: TelegramUser) -> Preferences:
    with session() as conn:
        conn.execute(
            """INSERT INTO user_preferences (telegram_user_id, language, topics)
               VALUES (%s, %s, %s) ON CONFLICT (telegram_user_id) DO UPDATE
               SET language=excluded.language, topics=excluded.topics, updated_at=now()""",
            (user["id"], body.language, body.topics),
        )
    return body


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)]
    story_id: int | None = None  # ask about this story only


@router.post("/ask")
def ask(body: Question, user: TelegramUser):
    allowed = runtime.load().ask_per_user_per_day
    with session() as conn:
        # Counted before answering, so quick repeats cannot slip past the limit.
        conn.execute("SELECT pg_advisory_xact_lock(724003, hashint8(%s))", (user["id"],))
        used = conn.execute(
            """SELECT count(*) AS n FROM ask_log
               WHERE telegram_user_id=%s AND created_at > now() - interval '1 day'""",
            (user["id"],),
        ).fetchone()["n"]
        if used >= allowed:
            raise HTTPException(429, "You have reached today's question limit")
        conn.execute(
            "INSERT INTO ask_log (telegram_user_id, outcome) VALUES (%s, 'asked')", (user["id"],)
        )
    return ask_news.answer(body.question, body.story_id)
