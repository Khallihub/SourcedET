"""SQLite storage. This is the shared contract between roles — change it only after a team sync.

Tables
------
sources      registry + health of each source            (Role 1)
items        one row per fetched article / post          (Role 1)
stories      a group of items about the same event        (Role 2)
story_items  membership of items in stories               (Role 2)
llm_calls    every AI call: tokens, latency, outcome      (Role 2 -> Role 4 cost model)
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.config import get_settings

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS sources (
    id          TEXT PRIMARY KEY,               -- slug from sources.yaml
    name        TEXT NOT NULL,
    type        TEXT NOT NULL CHECK (type IN ('rss','telegram')),
    url         TEXT NOT NULL,
    lang        TEXT NOT NULL CHECK (lang IN ('am','en','mixed')),
    status      TEXT NOT NULL DEFAULT 'unknown', -- ok | error | unknown
    last_ok_at  TEXT,
    last_error  TEXT,
    item_count  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS items (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id     TEXT NOT NULL REFERENCES sources(id),
    url           TEXT NOT NULL UNIQUE,
    title         TEXT NOT NULL,
    excerpt       TEXT NOT NULL DEFAULT '',     -- short text we may read; never the full article
    lang          TEXT NOT NULL,
    published_at  TEXT NOT NULL,                -- ISO-8601 UTC
    fetched_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    clustered     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_items_published ON items(published_at);
CREATE INDEX IF NOT EXISTS idx_items_clustered ON items(clustered);

CREATE TABLE IF NOT EXISTS stories (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    headline        TEXT NOT NULL,              -- headline of the lead item (always shown)
    summary         TEXT,                       -- AI summary (English), NULL until generated
    summary_am      TEXT,                       -- AI summary (Amharic)
    summary_status  TEXT NOT NULL DEFAULT 'pending', -- pending | ok | fallback
    topic           TEXT,
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    updated_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_stories_updated ON stories(updated_at);

CREATE TABLE IF NOT EXISTS story_items (
    story_id    INTEGER NOT NULL REFERENCES stories(id),
    item_id     INTEGER NOT NULL UNIQUE REFERENCES items(id),
    similarity  REAL,
    method      TEXT NOT NULL,                  -- seed | auto | llm
    PRIMARY KEY (story_id, item_id)
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    purpose        TEXT NOT NULL,               -- same_story | summarize | faithfulness
    model          TEXT NOT NULL,
    input_tokens   INTEGER,
    output_tokens  INTEGER,
    latency_ms     INTEGER,
    outcome        TEXT NOT NULL,               -- ok | error | refusal | invalid
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
"""


def connect() -> sqlite3.Connection:
    path = get_settings().database_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with session() as conn:
        conn.executescript(SCHEMA)
