"""HTTP API for the Mini App. The endpoint shapes below are the team contract.

GET /health                       per-source status (Role 4 monitors this)
GET /items?limit=                 raw ingested items (Checkpoint 1 proof)
GET /stories?topic=&cursor=       story feed, newest first
GET /stories/{id}                 story + every source item
GET /me                           Telegram user from verified initData
POST /admin/ingest                start a cycle now (X-Admin-Secret header); returns at once

Run: uvicorn app.api.main:app --reload
"""

import asyncio
import hmac
import logging
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.api.telegram_auth import InvalidInitData, validate_init_data
from app.config import get_settings
from app.db import close_db, init_db, session
from app.pipeline.run import run_cycle

log = logging.getLogger("zena.api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


async def _worker_loop(interval_minutes: int) -> None:
    while True:
        try:
            await asyncio.to_thread(run_cycle)
        except Exception:  # noqa: BLE001 — the loop must survive any single bad cycle
            log.exception("pipeline cycle failed")
        await asyncio.sleep(interval_minutes * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    s = get_settings()
    task = asyncio.create_task(_worker_loop(s.worker_interval_minutes)) if s.run_worker else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    close_db()


app = FastAPI(title="Zena API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"],
)


def telegram_user(x_telegram_init_data: str | None = Header(default=None)) -> dict | None:
    s = get_settings()
    if not x_telegram_init_data:
        if s.require_telegram_auth:
            raise HTTPException(401, "open this app from Telegram")
        return None
    try:
        return validate_init_data(x_telegram_init_data, s.telegram_bot_token)["user"]
    except InvalidInitData as exc:
        if s.require_telegram_auth:
            raise HTTPException(401, f"invalid Telegram session: {exc}") from exc
        return None


TelegramUser = Annotated[dict | None, Depends(telegram_user)]


@app.get("/health")
def health():
    with session() as conn:
        sources = conn.execute(
            """SELECT s.id, s.publisher, s.name, s.type, s.lang, s.status, s.last_ok_at,
                      count(i.id) AS item_count
               FROM sources s LEFT JOIN items i ON i.source_id=s.id GROUP BY s.id ORDER BY s.id"""
        ).fetchall()
        counts = conn.execute(
            """SELECT (SELECT count(*) FROM items) AS items,
                      (SELECT count(*) FROM stories) AS stories,
                      (SELECT count(*) FROM stories WHERE summary_status='ok') AS summarised"""
        ).fetchone()
    ok = sum(1 for s in sources if s["status"] == "ok")
    return {
        "status": "ok" if ok else "degraded",
        "sources_ok": ok,
        "sources_total": len(sources),
        **counts,
        "sources": sources,
    }


@app.get("/items")
def list_items(limit: Annotated[int, Query(ge=1, le=200)] = 50):
    with session() as conn:
        return conn.execute(
            """SELECT i.id, i.title, i.url, i.lang, i.published_at, s.name AS source
               FROM items i JOIN sources s ON s.id=i.source_id
               ORDER BY i.published_at DESC, i.id DESC LIMIT %s""",
            (limit,),
        ).fetchall()


def _parse_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        at, story_id = cursor.split("|")
        return datetime.fromisoformat(at), int(story_id)
    except ValueError as exc:
        raise HTTPException(422, "bad cursor") from exc


@app.get("/stories")
def list_stories(
    topic: str | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
):
    where, args = ["st.is_news"], {"limit": limit + 1}
    if topic:
        where.append("st.topic = %(topic)s")
        args["topic"] = topic
    if cursor:
        where.append("(st.updated_at, st.id) < (%(at)s, %(id)s)")
        args["at"], args["id"] = _parse_cursor(cursor)
    sql = f"""
        SELECT st.id, st.headline, st.summary_en, st.summary_am, st.summary_status, st.topic,
               st.updated_at,
               count(DISTINCT src.publisher) AS source_count,
               array_agg(DISTINCT src.publisher) AS source_names
        FROM stories st
        JOIN story_items si ON si.story_id=st.id
        JOIN items i ON i.id=si.item_id
        JOIN sources src ON src.id=i.source_id
        WHERE {" AND ".join(where)}
        GROUP BY st.id
        ORDER BY st.updated_at DESC, st.id DESC
        LIMIT %(limit)s"""
    with session() as conn:
        rows = conn.execute(sql, args).fetchall()
    more, rows = len(rows) > limit, rows[:limit]
    # The id breaks ties: many posts share a timestamp.
    next_cursor = f"{rows[-1]['updated_at'].isoformat()}|{rows[-1]['id']}" if more else None
    return {"stories": rows, "next_cursor": next_cursor}


@app.get("/stories/{story_id}")
def get_story(story_id: int):
    with session() as conn:
        story = conn.execute(
            """SELECT id, headline, summary_en, summary_am, summary_status, topic, updated_at
               FROM stories WHERE id=%s""",
            (story_id,),
        ).fetchone()
        if not story:
            raise HTTPException(404, "story not found")
        items = conn.execute(
            """SELECT i.id, i.title, i.excerpt, i.url, i.lang, i.published_at,
                      s.publisher AS source, s.type AS source_type
               FROM story_items si JOIN items i ON i.id=si.item_id
               JOIN sources s ON s.id=i.source_id
               WHERE si.story_id=%s ORDER BY i.published_at""",
            (story_id,),
        ).fetchall()
    return {**story, "items": items}


@app.get("/me")
def me(user: TelegramUser):
    return {"user": user}


@app.post("/admin/ingest", status_code=202)
def admin_ingest(tasks: BackgroundTasks, x_admin_secret: Annotated[str, Header()] = ""):
    secret = get_settings().admin_secret
    if not secret or not hmac.compare_digest(secret.encode(), x_admin_secret.encode()):
        raise HTTPException(403, "forbidden")
    tasks.add_task(run_cycle)
    return {"queued": True}
