"""Postgres + pgvector storage. This is the shared contract: change it only after a team sync.

sources      registry + health of each feed          items        one row per article / post
stories      items about the same event              story_items  which items belong to which story
llm_calls    every AI call (tokens, time, result)    ai_audit_events  every AI answer we rejected
users        readers: Telegram profile, choices, plan   payments  what was paid for Premium
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id          text PRIMARY KEY,                 -- slug from sources.yaml
    publisher   text NOT NULL,                    -- one outlet can have several feeds
    name        text NOT NULL,
    type        text NOT NULL,                    -- a key of ingest/plugins.py PLUGINS
    url         text NOT NULL,
    lang        text NOT NULL CHECK (lang IN ('am','en','mixed')),
    status      text NOT NULL DEFAULT 'unknown' CHECK (status IN ('ok','error','unknown')),
    last_ok_at  timestamptz,
    last_error  text
);

-- Sources are managed in the admin panel; sources.yaml only fills an empty table.
ALTER TABLE sources DROP CONSTRAINT IF EXISTS sources_type_check;
ALTER TABLE sources ADD COLUMN IF NOT EXISTS enabled boolean NOT NULL DEFAULT true;
ALTER TABLE sources ADD COLUMN IF NOT EXISTS fetch_minutes integer NOT NULL DEFAULT 10;
ALTER TABLE sources ADD COLUMN IF NOT EXISTS link_selector text;
ALTER TABLE sources ADD COLUMN IF NOT EXISTS last_fetched_at timestamptz;
ALTER TABLE sources ADD COLUMN IF NOT EXISTS failures integer NOT NULL DEFAULT 0; -- in a row

CREATE TABLE IF NOT EXISTS items (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id     text NOT NULL REFERENCES sources(id),
    url           text NOT NULL UNIQUE,
    content_hash  text NOT NULL,                  -- publisher + normalised title
    title         text NOT NULL,
    excerpt       text NOT NULL DEFAULT '',       -- short teaser, never the full article
    lang          text NOT NULL,
    published_at  timestamptz NOT NULL,
    fetched_at    timestamptz NOT NULL DEFAULT now(),
    embedding       vector,                       -- size left open until the model is final
    embedding_model text                          -- vectors of two models never mix
);
ALTER TABLE items ADD COLUMN IF NOT EXISTS image_url text;  -- the outlet's own picture, linked
CREATE INDEX IF NOT EXISTS items_published_idx ON items (published_at DESC);
CREATE INDEX IF NOT EXISTS items_hash_idx ON items (content_hash);

CREATE TABLE IF NOT EXISTS stories (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    headline        text NOT NULL,                -- a real outlet's headline, always shown
    summary_en      text,
    summary_am      text,
    summary_status  text NOT NULL DEFAULT 'pending'
                    CHECK (summary_status IN ('pending','ok','fallback')),
    topic           text,
    is_news         boolean NOT NULL DEFAULT true, -- false hides adverts the filters missed
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL           -- time of the newest item in the story
);
ALTER TABLE stories ADD COLUMN IF NOT EXISTS title_en text;  -- AI titles, shown once checked
ALTER TABLE stories ADD COLUMN IF NOT EXISTS title_am text;
ALTER TABLE stories ADD COLUMN IF NOT EXISTS differs_en text; -- where outlets disagree, if they do
ALTER TABLE stories ADD COLUMN IF NOT EXISTS differs_am text;
-- What each outlet leads with: [{"item_id": 1, "en": "...", "am": "..."}], one line per outlet.
ALTER TABLE stories ADD COLUMN IF NOT EXISTS coverage jsonb;
ALTER TABLE stories ADD COLUMN IF NOT EXISTS tone jsonb;  -- pipeline/tone.py; NULL = not read yet
ALTER TABLE stories ADD COLUMN IF NOT EXISTS hidden boolean NOT NULL DEFAULT false; -- by an admin
-- Different views on disputed stories (pipeline/views.py):
ALTER TABLE stories ADD COLUMN IF NOT EXISTS search_en text;
ALTER TABLE stories ADD COLUMN IF NOT EXISTS search_am text;
ALTER TABLE stories ADD COLUMN IF NOT EXISTS views_status text NOT NULL DEFAULT 'none'
    CHECK (views_status IN ('none','pending','ok','empty'));
ALTER TABLE stories ADD COLUMN IF NOT EXISTS views_forced boolean NOT NULL DEFAULT false; -- admin
ALTER TABLE stories ADD COLUMN IF NOT EXISTS views_at timestamptz;
CREATE TABLE IF NOT EXISTS story_views (           -- one sentence and a link, never the article
    story_id      bigint NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    position      integer NOT NULL,
    holder_group  text NOT NULL,
    stance        text NOT NULL CHECK (stance IN ('supports','opposes','mixed')),
    holder_en     text NOT NULL,
    holder_am     text NOT NULL,
    view_en       text NOT NULL,
    view_am       text NOT NULL,
    publisher     text NOT NULL,
    kind          text NOT NULL,                  -- as in pipeline/voices.yaml
    title         text NOT NULL,
    url           text NOT NULL,
    published_at  timestamptz NOT NULL
);
-- Drafts wait for a person. Views published before this rule had been read by hand, so they stay:
-- the column starts as true for the rows that exist, and as false for every new one.
ALTER TABLE story_views ADD COLUMN IF NOT EXISTS approved boolean NOT NULL DEFAULT true;
ALTER TABLE story_views ALTER COLUMN approved SET DEFAULT false;
ALTER TABLE story_views DROP CONSTRAINT IF EXISTS story_views_pkey;
CREATE UNIQUE INDEX IF NOT EXISTS story_views_place ON story_views (story_id, approved, position);
CREATE INDEX IF NOT EXISTS stories_feed_idx ON stories (updated_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS story_items (
    story_id    bigint NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    item_id     bigint NOT NULL UNIQUE REFERENCES items(id) ON DELETE CASCADE,
    similarity  real,
    method      text NOT NULL CHECK (method IN ('seed','auto','llm')),
    PRIMARY KEY (story_id, item_id)
);

-- Stands alone only because the AI could not be asked. Judged again once it can (cluster.py).
ALTER TABLE story_items ADD COLUMN IF NOT EXISTS undecided boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS story_pairs (           -- two stories found to be different things
    a         bigint NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    b         bigint NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    reports   integer NOT NULL,                   -- in both together when they were compared
    by_admin  boolean NOT NULL DEFAULT false,     -- split by a person: never joined again
    PRIMARY KEY (a, b),
    CHECK (a < b)
);
CREATE TABLE IF NOT EXISTS story_moves (           -- so shared links survive when stories join
    old_id    bigint PRIMARY KEY,
    story_id  bigint NOT NULL REFERENCES stories(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS llm_calls (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purpose        text NOT NULL,                 -- same_story | summarize | faithfulness
    model          text NOT NULL,
    input_tokens   integer,
    output_tokens  integer,
    latency_ms     integer,
    outcome        text NOT NULL,                 -- ok | error | refusal | invalid
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ai_audit_events (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    stage           text NOT NULL,                -- summarize | faithfulness
    story_id        bigint,
    issue           jsonb NOT NULL,
    fallback_used   text NOT NULL,
    prompt_version  text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS app_state (             -- admin settings, worker heartbeat, requests
    key         text PRIMARY KEY,
    value       jsonb NOT NULL,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

DO $$ BEGIN  -- an earlier version called this table user_preferences
    IF to_regclass('user_preferences') IS NOT NULL AND to_regclass('users') IS NULL THEN
        ALTER TABLE user_preferences RENAME TO users;
    END IF;
END $$;
CREATE TABLE IF NOT EXISTS users (
    telegram_user_id  bigint PRIMARY KEY,
    language          text NOT NULL DEFAULT 'am' CHECK (language IN ('am','en')),
    topics            text[] NOT NULL DEFAULT '{}',
    updated_at        timestamptz NOT NULL DEFAULT now()
);

-- Sent by Telegram at sign-in:
ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name text NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_name text NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS username text NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS photo_url text;
-- Optional, typed by the reader:
ALTER TABLE users ADD COLUMN IF NOT EXISTS city text NOT NULL DEFAULT '';
ALTER TABLE users ADD COLUMN IF NOT EXISTS occupation text NOT NULL DEFAULT '';
-- Subscription. Premium without an end date does not expire.
ALTER TABLE users ADD COLUMN IF NOT EXISTS plan text NOT NULL DEFAULT 'free'
    CHECK (plan IN ('free','plus'));
ALTER TABLE users ADD COLUMN IF NOT EXISTS plan_until timestamptz;
ALTER TABLE users ADD COLUMN IF NOT EXISTS plus_requested_at timestamptz;
ALTER TABLE users ADD COLUMN IF NOT EXISTS digest boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS digest_hour smallint NOT NULL DEFAULT 8; -- Addis Ababa
ALTER TABLE users ADD COLUMN IF NOT EXISTS digest_sent_on date;
ALTER TABLE users ADD COLUMN IF NOT EXISTS blocked boolean NOT NULL DEFAULT false;
ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_seen_at timestamptz;

CREATE TABLE IF NOT EXISTS payments (              -- Premium through Chapa (app/payments.py)
    tx_ref            text PRIMARY KEY,            -- ours, random
    telegram_user_id  bigint REFERENCES users(telegram_user_id) ON DELETE SET NULL,
    amount_birr       integer NOT NULL,
    days              integer NOT NULL,
    test              boolean NOT NULL,            -- test mode: no real money
    status            text NOT NULL DEFAULT 'pending'
                      CHECK (status IN ('pending','paid','failed')),
    chapa_ref         text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    paid_at           timestamptz
);
CREATE INDEX IF NOT EXISTS payments_user_idx ON payments (telegram_user_id, created_at);

CREATE TABLE IF NOT EXISTS ask_log (               -- for the daily limit; questions are not kept
    telegram_user_id  bigint NOT NULL,
    outcome           text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ask_log_user_idx ON ask_log (telegram_user_id, created_at);
"""


@lru_cache
def get_pool() -> ConnectionPool:
    return ConnectionPool(
        get_settings().database_url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        configure=_configure,
        open=True,
    )


def _configure(conn: psycopg.Connection) -> None:
    register_vector(conn)
    conn.commit()


@contextmanager
def session() -> Iterator[psycopg.Connection]:
    """One transaction: commits on success, rolls back on error."""
    with get_pool().connection() as conn:
        yield conn


def init_db() -> None:
    # The extension must exist before the pool can register the vector type.
    with psycopg.connect(get_settings().database_url) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(724001)")  # two processes may start together
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(SCHEMA)


def close_db() -> None:
    if get_pool.cache_info().currsize:
        get_pool().close()
        get_pool.cache_clear()
