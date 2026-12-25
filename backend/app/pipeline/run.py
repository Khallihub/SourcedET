"""One full cycle: ingest -> embed -> group -> join stories -> summarise -> tone -> other views.

Run once:       python -m app.pipeline.run
Group again:    python -m app.pipeline.run --regroup
                (after changing thresholds or prompts, or after adding AI credentials;
                it rebuilds every story, so links to old stories stop working)
"""

import logging
import sys

import psycopg

from app.config import get_settings
from app.db import close_db, init_db, session
from app.ingest.runner import run_ingest
from app.pipeline.cluster import run_clustering, run_joining
from app.pipeline.embed import embed_new_items
from app.pipeline.summarize import run_summaries
from app.pipeline.tone import run_tone
from app.pipeline.views import run_views

log = logging.getLogger("zena.pipeline")
CYCLE_LOCK = 724002


def run_cycle(force: bool = True) -> dict:
    # The tables are made at start-up. Doing it here too once locked against a running fetch.
    # Only one cycle at a time, even with two processes. Postgres frees it if we crash.
    with psycopg.connect(get_settings().database_url, autocommit=True) as lock:
        if not lock.execute("SELECT pg_try_advisory_lock(%s)", (CYCLE_LOCK,)).fetchone()[0]:
            log.info("a cycle is already running, skipping this one")
            return {"skipped": True}
        report = {
            "ingest": run_ingest(force),
            "embedded": embed_new_items(),
            "cluster": run_clustering(),
            "joined": run_joining(),
            "summaries": run_summaries(),
            "tone": run_tone(),
            "views": run_views(),
        }
    log.info("cycle done: %s", report)
    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    init_db()
    if "--regroup" in sys.argv:
        with session() as conn:
            conn.execute("DELETE FROM stories")  # items stay; story_items go with the stories
    print(run_cycle())
    close_db()
