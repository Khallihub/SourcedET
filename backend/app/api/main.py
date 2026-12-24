"""HTTP API. Run: uvicorn app.api.main:app --reload

/health             quick check for the hosting platform, with totals
/readyz             200 only when the database answers
/items              the newest raw items
/api/v1/...         the Mini App (app/api/public.py)
/api/v1/admin/...   the admin panel (app/api/admin.py)
"""

import logging
import threading
from contextlib import asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app import worker
from app.api import admin, protect, public
from app.config import get_settings
from app.db import close_db, get_pool, init_db, session
from app.ingest.runner import seed_sources

protect.log_request_ids()
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s [%(request_id)s] %(message)s"
)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("zena.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_sources()
    if get_settings().allow_dev_auth:
        log.warning("ALLOW_DEV_AUTH is on: anyone can act as the test user. Local use only.")
    stop = threading.Event()
    thread = threading.Thread(target=worker.loop, args=(stop,), daemon=True)
    if get_settings().run_worker:
        thread.start()
    yield
    stop.set()
    if thread.is_alive():
        thread.join(timeout=10)
    close_db()


app = FastAPI(title="ZenaPulse API", version="0.2.0", lifespan=lifespan)
protect.install(app)
app.add_middleware(  # added last, so it wraps the rest: refusals are readable in the browser too
    CORSMiddleware,
    allow_origins=[o.strip() for o in get_settings().cors_origins.split(",")],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)
app.include_router(public.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    with session() as conn:
        counts = conn.execute(
            """SELECT (SELECT count(*) FROM sources WHERE enabled) AS sources_total,
                      (SELECT count(*) FROM sources WHERE enabled AND status='ok') AS sources_ok,
                      (SELECT count(*) FROM items) AS items,
                      (SELECT count(*) FROM stories) AS stories,
                      (SELECT count(*) FROM stories WHERE summary_status='ok') AS summarised"""
        ).fetchone()
    return {"status": "ok" if counts["sources_ok"] else "degraded", **counts}


@app.get("/readyz")
def ready():
    try:
        with get_pool().connection(timeout=3) as conn:
            conn.execute("SELECT 1 FROM stories LIMIT 1")
    except psycopg.Error as exc:  # includes "no free connection in time"
        raise HTTPException(503, "The database does not answer") from exc
    return {"status": "ready"}


@app.get("/items")
def list_items(limit: Annotated[int, Query(ge=1, le=200)] = 50):
    with session() as conn:
        return conn.execute(
            """SELECT i.id, i.title, i.url, i.lang, i.published_at, s.name AS source
               FROM items i JOIN sources s ON s.id=i.source_id
               ORDER BY i.published_at DESC, i.id DESC LIMIT %s""",
            (limit,),
        ).fetchall()
