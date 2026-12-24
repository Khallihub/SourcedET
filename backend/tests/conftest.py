import os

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
    ADMIN_SECRET="test-secret",
)


@pytest.fixture
def db():
    from app.db import init_db, session

    init_db()
    with psycopg.connect(TEST_DB) as conn:
        conn.execute(
            "TRUNCATE sources, items, stories, story_items, llm_calls, ai_audit_events "
            "RESTART IDENTITY CASCADE"
        )
    return session


@pytest.fixture
def add_item(db):
    """add_item("Fana", "headline") stores one item as if that outlet had published it."""
    from app.ingest.normalize import RawItem, detect_lang
    from app.ingest.runner import _upsert_source, store_items

    count = 0

    def add(publisher: str, title: str, excerpt: str = "", at: str = "2026-12-24T05:00:00Z") -> int:
        nonlocal count
        count += 1
        src = {"id": publisher.lower(), "publisher": publisher, "name": publisher,
               "type": "rss", "url": "x", "lang": "en"}
        item = RawItem(src["id"], f"https://a/{count}", title, excerpt, at, detect_lang(title))
        with db() as conn:
            _upsert_source(conn, src)
            return store_items(conn, publisher, [item])

    return add
