"""HTTP API for the Mini App. The endpoint shapes below are the team contract.

GET /health                       per-source status (Role 4 monitors this)
GET /items?limit=                 raw ingested items (Checkpoint 1 proof)
GET /stories?topic=&lang=&cursor= story feed, newest first
GET /stories/{id}                 story + every source item
GET /me                           Telegram user from verified initData

Run: uvicorn app.api.main:app --reload
"""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.api.telegram_auth import InvalidInitData, validate_init_data
from app.config import get_settings
from app.db import init_db, session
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


app = FastAPI(title="Zena API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["GET"],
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


@app.get("/health")
def health():
    with session() as conn:
        sources = [dict(r) for r in conn.execute("SELECT * FROM sources ORDER BY id")]
        counts = conn.execute(
            """SELECT (SELECT COUNT(*) FROM items) AS items,
                      (SELECT COUNT(*) FROM stories) AS stories,
                      (SELECT COUNT(*) FROM stories WHERE summary_status='ok') AS summarised"""
        ).fetchone()
    ok = sum(1 for s in sources if s["status"] == "ok")
    return {
        "status": "ok" if ok else "degraded",
        "sources_ok": ok,
        "sources_total": len(sources),
        **dict(counts),
        "sources": sources,
    }


@app.get("/items")
def list_items(limit: int = Query(50, le=200)):
    with session() as conn:
        rows = conn.execute(
            """SELECT i.id, i.title, i.url, i.lang, i.published_at, s.name AS source
               FROM items i JOIN sources s ON s.id=i.source_id
               ORDER BY i.published_at DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/stories")
def list_stories(
    topic: str | None = None,
    lang: str | None = Query(None, pattern="^(am|en)$"),
    cursor: str | None = Query(None, description="updated_at of the last story you saw"),
    limit: int = Query(20, le=50),
    user: dict | None = Depends(telegram_user),
):
    where, args = ["1=1"], []
    if topic:
        where.append("st.topic=?")
        args.append(topic)
    if cursor:
        where.append("st.updated_at < ?")
        args.append(cursor)
    if lang:
        where.append("EXISTS (SELECT 1 FROM story_items x JOIN items y ON y.id=x.item_id "
                     "WHERE x.story_id=st.id AND y.lang IN (?, 'mixed'))")
        args.append(lang)
    sql = f"""
        SELECT st.id, st.headline, st.summary, st.summary_am, st.summary_status, st.topic,
               st.updated_at,
               COUNT(si.item_id) AS source_count,
               GROUP_CONCAT(DISTINCT src.name) AS source_names
        FROM stories st
        JOIN story_items si ON si.story_id=st.id
        JOIN items i ON i.id=si.item_id
        JOIN sources src ON src.id=i.source_id
        WHERE {' AND '.join(where)}
        GROUP BY st.id
        ORDER BY st.updated_at DESC
        LIMIT ?"""
    with session() as conn:
        rows = [dict(r) for r in conn.execute(sql, (*args, limit))]
    for r in rows:
        r["source_names"] = (r["source_names"] or "").split(",")
    next_cursor = rows[-1]["updated_at"] if len(rows) == limit else None
    return {"stories": rows, "next_cursor": next_cursor}


@app.get("/stories/{story_id}")
def get_story(story_id: int):
    with session() as conn:
        story = conn.execute("SELECT * FROM stories WHERE id=?", (story_id,)).fetchone()
        if not story:
            raise HTTPException(404, "story not found")
        items = conn.execute(
            """SELECT i.id, i.title, i.excerpt, i.url, i.lang, i.published_at,
                      s.name AS source, s.status AS source_status
               FROM story_items si JOIN items i ON i.id=si.item_id
               JOIN sources s ON s.id=i.source_id
               WHERE si.story_id=? ORDER BY i.published_at""",
            (story_id,),
        ).fetchall()
    return {**dict(story), "items": [dict(i) for i in items]}


@app.get("/me")
def me(user: dict | None = Depends(telegram_user)):
    return {"user": user}
