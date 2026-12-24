import os
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql://zena:zena@localhost:5433/zena_test")
assert TEST_DB.rsplit("/", 1)[-1].endswith("_test"), "tests wipe their database"
os.environ.update(
    DATABASE_URL=TEST_DB,
    RUN_WORKER="false",
    LLM_ENABLED="false",
    EMBEDDER="hash",
    SIM_ASK_LLM="0.4",
    SIM_AUTO_MERGE="0.8",
    ADMIN_SECRET="test-secret-long-enough",
    TELEGRAM_BOT_TOKEN="123456:TEST-TOKEN",
    CHAPA_SECRET_KEY="",
    CHAPA_LIVE="false",
)


@pytest.fixture
def db():
    from app.db import init_db, session

    init_db()
    with psycopg.connect(TEST_DB) as conn:
        conn.execute(
            "TRUNCATE sources, items, stories, story_items, llm_calls, ai_audit_events, "
            "app_state, users, ask_log, story_views "
            "RESTART IDENTITY CASCADE"
        )
    return session


@pytest.fixture
def add_item(db):
    """add_item("Fana", "headline") stores one item as if that outlet had published it."""
    from app.ingest.normalize import RawItem, detect_lang
    from app.ingest.runner import insert_source, store_items

    count = 0

    def add(publisher: str, title: str, excerpt: str = "", at: str | None = None) -> int:
        nonlocal count
        count += 1
        src = {"id": publisher.lower(), "publisher": publisher, "name": publisher,
               "type": "rss", "url": "x", "lang": "en"}
        at = at or (datetime.now(UTC) - timedelta(hours=1)).replace(microsecond=0).isoformat()
        item = RawItem(src["id"], f"https://a/{count}", title, excerpt, at, detect_lang(title))
        with db() as conn:
            if not conn.execute("SELECT 1 FROM sources WHERE id=%s", (src["id"],)).fetchone():
                insert_source(conn, src)
            return store_items(conn, publisher, [item])

    return add


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from app.api import protect
    from app.api.main import app

    protect.requests.hits.clear()
    protect.wrong_secrets.hits.clear()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def stories(add_item):
    """stories() embeds and groups everything added so far."""

    def build() -> dict:
        from app.pipeline.cluster import run_clustering
        from app.pipeline.embed import embed_new_items

        embed_new_items()
        return run_clustering()

    return build
