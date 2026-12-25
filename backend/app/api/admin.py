"""Admin panel endpoints. Every one needs the X-Admin-Secret header."""

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StringConstraints, model_validator

from app import payments, runtime, users
from app.api.auth import admin
from app.db import session
from app.ingest.plugins import PLUGINS
from app.ingest.runner import fetch_source, http_client, insert_source
from app.pipeline.llm import ai_off_reason, spent_today_usd
from app.pipeline.prompts import TOPICS

router = APIRouter(prefix="/api/v1/admin", dependencies=[Depends(admin)])
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


class SourceIn(BaseModel):
    name: Name
    publisher: Name  # feeds of one outlet share this, so an outlet never counts twice
    type: Literal[tuple(PLUGINS)]
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]
    lang: Literal["am", "en", "mixed"]
    enabled: bool = True
    fetch_minutes: int = Field(60, ge=5, le=1440)
    link_selector: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""

    @model_validator(mode="after")
    def _tidy(self):
        self.url = PLUGINS[self.type].clean_url(self.url)
        return self


def _no_duplicate(conn, body: SourceIn, source_id: str = "") -> None:
    row = conn.execute(
        "SELECT name FROM sources WHERE type=%s AND lower(url)=lower(%s) AND id<>%s",
        (body.type, body.url, source_id),
    ).fetchone()
    if row:
        raise HTTPException(409, f"This address is already used by {row['name']}")


def _rebuild_stories(conn, story_ids: list[int]) -> None:
    """After items left: drop empty stories, and write the others again from what remains."""
    conn.execute(
        """DELETE FROM stories st WHERE id = ANY(%s)
           AND NOT EXISTS (SELECT 1 FROM story_items si WHERE si.story_id = st.id)""",
        (story_ids,),
    )
    conn.execute("DELETE FROM story_views WHERE story_id = ANY(%s)", (story_ids,))
    conn.execute(
        """UPDATE stories st SET summary_status='pending', title_en=NULL, title_am=NULL,
                  summary_en=NULL, summary_am=NULL, differs_en=NULL, differs_am=NULL,
                  coverage=NULL, tone=NULL, headline=rest.headline, updated_at=rest.latest,
                  views_status='none', views_at=NULL
           FROM (SELECT si.story_id, max(i.published_at) AS latest,
                        (array_agg(i.title ORDER BY i.published_at))[1] AS headline
                 FROM story_items si JOIN items i ON i.id=si.item_id
                 WHERE si.story_id = ANY(%s) GROUP BY si.story_id) rest
           WHERE st.id = rest.story_id""",
        (story_ids,),
    )


@router.get("/overview")
def overview():
    with session() as conn:
        counts = conn.execute(
            """SELECT (SELECT count(*) FROM items) AS items,
                      (SELECT count(*) FROM stories) AS stories,
                      (SELECT count(*) FROM stories WHERE summary_status='ok') AS summarised,
                      (SELECT count(*) FROM (SELECT 1 FROM story_items GROUP BY story_id
                                             HAVING count(*) > 1) g) AS grouped,
                      (SELECT count(*) FROM items
                       WHERE published_at > now() - interval '1 day') AS items_24h,
                      (SELECT count(*) FROM stories
                       WHERE updated_at > now() - interval '1 day') AS stories_24h,
                      (SELECT count(*) FROM stories WHERE summary_status='fallback') AS fallbacks,
                      (SELECT count(*) FROM sources WHERE enabled) AS sources_on,
                      (SELECT count(*) FROM sources WHERE enabled AND status='ok') AS sources_ok,
                      (SELECT count(DISTINCT story_id) FROM story_views WHERE NOT approved)
                          AS views_waiting,
                      (SELECT count(*) FROM users) AS users,
                      (SELECT count(*) FROM users WHERE plus_requested_at IS NOT NULL)
                          AS plus_requests,
                      (SELECT count(*) FROM llm_calls
                       WHERE created_at > now() - interval '1 day') AS ai_calls_24h,
                      (SELECT outcome = 'error' FROM llm_calls ORDER BY id DESC LIMIT 1)
                          AS ai_last_call_failed"""
        ).fetchone()
        rejected = conn.execute(
            """SELECT id, stage, story_id, issue, created_at FROM ai_audit_events
               ORDER BY id DESC LIMIT 50"""
        ).fetchall()
    return {
        **counts,
        "daily_ai_budget_usd": runtime.load().daily_ai_budget_usd,
        "ai_off_reason": ai_off_reason(),
        "ai_spent_today_usd": round(spent_today_usd(), 4),
        "worker_seen": runtime.get_state("worker_seen"),
        "last_cycle": runtime.get_state("last_cycle"),
        "fetch_requested": runtime.get_state("run_requested") is not None,
        "rejected": rejected,
    }


@router.post("/ingest", status_code=202)
def request_ingest():
    """Leaves a note for the worker, which looks every 15 seconds. Nothing is fetched here."""
    runtime.set_state("run_requested", {"at": datetime.now(UTC).isoformat()})
    return {"queued": True}


@router.get("/sources")
def list_sources():
    quiet = runtime.load().source_quiet_hours
    with session() as conn:
        rows = conn.execute(
            """SELECT s.*, count(i.id) AS item_count,
                      count(i.id) FILTER (WHERE i.published_at > now() - interval '1 day')
                          AS items_24h,
                      max(i.published_at) AS newest_item_at,
                      coalesce(max(i.published_at) < now() - make_interval(hours => %s), false)
                          AS quiet
               FROM sources s LEFT JOIN items i ON i.source_id=s.id
               GROUP BY s.id ORDER BY s.publisher, s.type""",
            (quiet,),
        ).fetchall()
    return {"sources": rows, "types": {key: p.label for key, p in PLUGINS.items()}}


@router.post("/sources/preview")
def preview_source(body: SourceIn):
    """Read the source once and show what would come in. Nothing is stored."""
    src = {**body.model_dump(), "id": "preview"}
    try:
        with http_client() as client:
            items = fetch_source(src, client)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(422, f"Could not read this source: {exc}") from exc
    items.sort(key=lambda i: i.published_at, reverse=True)
    return {
        "count": len(items),
        "items": [
            {"title": i.title, "url": i.url, "published_at": i.published_at, "lang": i.lang}
            for i in items[:8]
        ],
    }


@router.post("/sources", status_code=201)
def add_source(body: SourceIn):
    slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-") or "source"
    with session() as conn:
        _no_duplicate(conn, body)
        source_id, n = f"{body.type}-{slug}", 1
        while conn.execute("SELECT 1 FROM sources WHERE id=%s", (source_id,)).fetchone():
            n += 1
            source_id = f"{body.type}-{slug}-{n}"
        insert_source(conn, {**body.model_dump(), "id": source_id})
    return {"id": source_id}


@router.put("/sources/{source_id}")
def update_source(source_id: str, body: SourceIn):
    with session() as conn:
        _no_duplicate(conn, body, source_id)
        found = conn.execute(
            """UPDATE sources SET name=%(name)s, publisher=%(publisher)s, type=%(type)s,
                      url=%(url)s, lang=%(lang)s, enabled=%(enabled)s,
                      fetch_minutes=%(fetch_minutes)s, link_selector=%(link_selector)s,
                      status=CASE WHEN url<>%(url)s OR type<>%(type)s THEN 'unknown'
                                  ELSE status END,
                      failures=0  -- an edit may be the fix, so do not wait to try it
               WHERE id=%(id)s""",
            {**body.model_dump(), "id": source_id},
        ).rowcount
    if not found:
        raise HTTPException(404, "source not found")
    return {"id": source_id}


@router.delete("/sources/{source_id}")
def remove_source(source_id: str):
    """Remove the source and its news. To stop reading but keep the news, pause it instead."""
    with session() as conn:
        if not conn.execute(
            "SELECT 1 FROM sources WHERE id=%s FOR UPDATE", (source_id,)
        ).fetchone():
            raise HTTPException(404, "source not found")
        touched = conn.execute(
            """SELECT DISTINCT si.story_id FROM story_items si JOIN items i ON i.id=si.item_id
               WHERE i.source_id=%s""",
            (source_id,),
        ).fetchall()
        removed = conn.execute("DELETE FROM items WHERE source_id=%s", (source_id,)).rowcount
        _rebuild_stories(conn, [r["story_id"] for r in touched])
        conn.execute("DELETE FROM sources WHERE id=%s", (source_id,))
    return {"removed_items": removed}


@router.get("/stories")
def list_stories(
    q: Annotated[str, Query(max_length=100)] = "", grouped: bool = False, waiting: bool = False
):
    """waiting: only stories with a draft of different views that nobody has approved yet."""
    with session() as conn:
        return conn.execute(
            """SELECT st.id, st.headline, st.topic, st.summary_status, st.is_news, st.hidden,
                      st.updated_at, st.views_status, st.views_at,
                      (SELECT coalesce(json_agg(v ORDER BY v.approved, v.position), '[]')
                       FROM story_views v WHERE v.story_id = st.id) AS views,
                      json_agg(json_build_object('id', i.id, 'title', i.title, 'url', i.url,
                          'publisher', s.publisher, 'similarity', si.similarity,
                          'method', si.method) ORDER BY i.published_at) AS items
               FROM stories st JOIN story_items si ON si.story_id=st.id
               JOIN items i ON i.id=si.item_id JOIN sources s ON s.id=i.source_id
               WHERE NOT %(waiting)s OR EXISTS (SELECT 1 FROM story_views v
                                                WHERE v.story_id = st.id AND NOT v.approved)
               GROUP BY st.id
               HAVING (NOT %(grouped)s OR count(*) > 1)
                  AND (%(q)s = '' OR bool_or(strpos(lower(i.title), lower(%(q)s)) > 0))
               ORDER BY st.updated_at DESC, st.id DESC LIMIT 60""",
            {"q": q.strip(), "grouped": grouped, "waiting": waiting},
        ).fetchall()


class StoryPatch(BaseModel):
    hidden: bool


@router.patch("/stories/{story_id}")
def hide_story(story_id: int, body: StoryPatch):
    with session() as conn:
        # Showing a story again also overrules the AI when it called real news an advert.
        found = conn.execute(
            """UPDATE stories SET hidden=%(hidden)s, is_news = is_news OR NOT %(hidden)s
               WHERE id=%(id)s""",
            {"hidden": body.hidden, "id": story_id},
        ).rowcount
    if not found:
        raise HTTPException(404, "story not found")
    return {"hidden": body.hidden}


@router.post("/stories/{story_id}/views", status_code=202)
def find_story_views(story_id: int):
    """Look for different views in the next cycle, also when the AI did not call it disputed.
    What is found becomes a draft, never a published section."""
    with session() as conn:
        found = conn.execute(
            """UPDATE stories SET views_forced=true, views_status='pending',
                      summary_status=CASE WHEN search_en IS NULL THEN 'pending'
                                          ELSE summary_status END
               WHERE id=%s AND is_news""",
            (story_id,),
        ).rowcount
    if not found:
        raise HTTPException(404, "story not found")
    return {"requested": True}


class DraftSeen(BaseModel):
    views_at: datetime  # of the draft on the admin's screen


def _lock_draft(conn, story_id: int, seen: datetime) -> None:
    """Only the draft the admin has read may be judged: a new search may have replaced it."""
    story = conn.execute(
        "SELECT views_at FROM stories WHERE id=%s FOR UPDATE", (story_id,)
    ).fetchone()
    waits = conn.execute(
        "SELECT 1 FROM story_views WHERE story_id=%s AND NOT approved LIMIT 1", (story_id,)
    ).fetchone()
    if not story or not waits:
        raise HTTPException(404, "no views are waiting on this story")
    if story["views_at"] != seen:
        raise HTTPException(409, "these views have changed. Reload and read them again")


@router.post("/stories/{story_id}/views/approve")
def approve_story_views(story_id: int, body: DraftSeen):
    """Show the draft to readers, in place of the views shown until now."""
    with session() as conn:
        _lock_draft(conn, story_id, body.views_at)
        conn.execute("DELETE FROM story_views WHERE story_id=%s AND approved", (story_id,))
        conn.execute("UPDATE story_views SET approved=true WHERE story_id=%s", (story_id,))
    return {"approved": True}


@router.post("/stories/{story_id}/views/reject")
def reject_story_views(story_id: int, body: DraftSeen):
    """Drop the draft. Views approved earlier stay."""
    with session() as conn:
        _lock_draft(conn, story_id, body.views_at)
        conn.execute("DELETE FROM story_views WHERE story_id=%s AND NOT approved", (story_id,))
        conn.execute(
            "UPDATE stories SET views_status='empty' WHERE id=%s AND views_status='ok'", (story_id,)
        )
    return {"rejected": True}


@router.delete("/stories/{story_id}/views")
def remove_story_views(story_id: int):
    """Take the published views away from readers. A waiting draft stays."""
    with session() as conn:
        conn.execute("DELETE FROM story_views WHERE story_id=%s AND approved", (story_id,))
        conn.execute(
            """UPDATE stories SET views_status='empty', views_forced=false, views_at=now()
               WHERE id=%s AND NOT EXISTS (SELECT 1 FROM story_views WHERE story_id=%s)""",
            (story_id, story_id),
        )
    return {"removed": True}


@router.post("/stories/{story_id}/split/{item_id}", status_code=201)
def split_story(story_id: int, item_id: int):
    """Take one report out of a wrong group and give it its own story."""
    with session() as conn:
        members = conn.execute(
            """SELECT i.id, i.title, i.published_at FROM story_items si
               JOIN items i ON i.id=si.item_id WHERE si.story_id=%s FOR UPDATE OF si""",
            (story_id,),
        ).fetchall()
        item = next((m for m in members if m["id"] == item_id), None)
        if item is None:
            raise HTTPException(404, "this report is not in this story")
        if len(members) == 1:
            raise HTTPException(409, "this story has only one report")
        new_id = conn.execute(
            "INSERT INTO stories (headline, updated_at) VALUES (%s, %s) RETURNING id",
            (item["title"], item["published_at"]),
        ).fetchone()["id"]
        conn.execute(
            """UPDATE story_items SET story_id=%s, method='seed', similarity=NULL,
                      undecided=false
               WHERE item_id=%s""",
            (new_id, item_id),
        )
        conn.execute(  # a person decided, so the pipeline must not join them again
            "INSERT INTO story_pairs (a, b, reports, by_admin) VALUES (%s, %s, %s, true)",
            (story_id, new_id, len(members)),
        )
        _rebuild_stories(conn, [story_id])
    return {"id": new_id}


@router.get("/users")
def list_users(
    q: Annotated[str, Query(max_length=60)] = "",
    show: Literal["all", "plus", "requests", "blocked"] = "all",
):
    return users.search(q.strip().removeprefix("@"), show)


class UserPatch(BaseModel):
    plan: Literal["free", "plus"] | None = None
    plus_days: int | None = Field(30, ge=1, le=3650)  # null = no end date
    blocked: bool | None = None


@router.patch("/users/{user_id}")
def change_user(user_id: int, body: UserPatch):
    if not users.profile(user_id):
        raise HTTPException(404, "user not found")
    if body.plan:
        users.set_plan(user_id, body.plan, body.plus_days)
    if body.blocked is not None:
        users.set_blocked(user_id, body.blocked)
    return users.profile(user_id)


@router.delete("/users/{user_id}")
def remove_user(user_id: int):
    users.delete(user_id)
    return {"deleted": True}


@router.get("/payments")
def list_payments():
    return payments.latest()


@router.get("/settings")
def get_settings_():
    return {"settings": runtime.load(), "all_topics": TOPICS}


@router.put("/settings")
def put_settings(body: runtime.RuntimeSettings) -> runtime.RuntimeSettings:
    runtime.save(body)
    return body
