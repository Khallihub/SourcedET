"""One full cycle: ingest -> cluster -> summarise.

Run once:  python -m app.pipeline.run
"""

import logging

from app.db import init_db
from app.ingest.runner import run_ingest
from app.pipeline.cluster import run_clustering
from app.pipeline.summarize import run_summaries

log = logging.getLogger("zena.pipeline")


def run_cycle() -> dict:
    init_db()
    report = {"ingest": run_ingest(), "cluster": run_clustering(), "summaries": run_summaries()}
    log.info("cycle done: %s", report)
    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    print(run_cycle())
