"""The background worker: collects news on schedule and when an admin asks for it.

Run as its own process:  python -m app.worker
On a host with a single process, RUN_WORKER=true runs the same loop beside the API instead.
"""

import logging
import threading
from datetime import UTC, datetime

from app import digest, runtime
from app.db import close_db, init_db, session
from app.ingest.runner import DUE
from app.pipeline.llm import ai_off_reason, out_of_models
from app.pipeline.run import run_cycle
from app.runtime import set_state

log = logging.getLogger("zena.worker")
TICK_SECONDS = 15


def _take_request() -> dict | None:
    """Claim an admin's "fetch now" request, so it runs once even with two workers."""
    with session() as conn:
        row = conn.execute(
            "DELETE FROM app_state WHERE key='run_requested' RETURNING value"
        ).fetchone()
    return row["value"] if row else None


def _any_source_due() -> bool:
    with session() as conn:
        return bool(
            conn.execute(
                f"SELECT 1 FROM sources WHERE {DUE} LIMIT 1"
            ).fetchone()
        )


def _work_left() -> bool:
    """Reports to group, summaries or views still to do, for example after a restart. Only while
    the AI can be asked: otherwise the next due source is soon enough."""
    if ai_off_reason() or out_of_models():
        return False
    s = runtime.load()
    with session() as conn:
        return conn.execute(
            """SELECT EXISTS (SELECT 1 FROM items i WHERE NOT EXISTS
                              (SELECT 1 FROM story_items si WHERE si.item_id = i.id))
                   OR (%s AND EXISTS (SELECT 1 FROM stories WHERE summary_status = 'pending'
                              AND NOT hidden
                              AND updated_at > now() - make_interval(days => %s)))
                   OR (%s AND EXISTS (SELECT 1 FROM stories WHERE views_status = 'pending'
                              AND summary_status = 'ok' AND search_en IS NOT NULL
                              AND is_news AND NOT hidden)) AS yes""",
            (s.summaries_per_cycle > 0, s.story_max_age_days, s.show_views),
        ).fetchone()["yes"]


def tick() -> dict | None:
    set_state("worker_seen", {"at": datetime.now(UTC).isoformat()})
    requested = _take_request()
    if requested is None and not _any_source_due() and not _work_left():
        return None
    report = run_cycle(force=requested is not None)
    set_state("last_cycle", {"at": datetime.now(UTC).isoformat(), "report": report})
    return report


def loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            tick()
        except Exception:  # noqa: BLE001 — the loop must survive any single bad cycle
            log.exception("worker cycle failed")
        try:
            digest.send_due()
        except Exception:  # noqa: BLE001 — news collection must not depend on messages
            log.exception("daily digest failed")
        stop.wait(TICK_SECONDS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    init_db()
    try:
        loop(threading.Event())
    except KeyboardInterrupt:
        close_db()
