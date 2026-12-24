"""Try every source in the database (paused ones too) without storing anything.

Usage: python -m app.ingest.check
"""

from app.db import close_db, init_db, session
from app.ingest import telegram
from app.ingest.runner import fetch_source, http_client, seed_sources


def main() -> None:
    init_db()
    seed_sources()
    with session() as conn:
        sources = conn.execute("SELECT * FROM sources ORDER BY id").fetchall()
    with http_client() as client, telegram.reuse_session():
        for src in sources:
            flag = "on " if src["enabled"] else "off"
            try:
                items = fetch_source(src, client)
                newest = max((i.published_at for i in items), default="-")
                print(f"OK   [{flag}] {src['id']:20} {len(items):3} items  newest={newest}")
            except Exception as exc:  # noqa: BLE001
                print(f"FAIL [{flag}] {src['id']:20} {type(exc).__name__}: {str(exc)[:120]}")
    close_db()


if __name__ == "__main__":
    main()
