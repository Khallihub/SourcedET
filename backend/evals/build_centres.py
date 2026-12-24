"""Measure the average vector of each language from stored items (see app/pipeline/embed.py).

Usage: python -m evals.build_centres
Afterwards change E5Embedder.name, so stored items are embedded again.
"""

import numpy as np

from app.db import close_db, session
from app.pipeline.embed import CENTRES, get_embedder, item_text


def main() -> None:
    centres = {}
    for lang in ("am", "en"):
        with session() as conn:
            rows = conn.execute(
                "SELECT title, excerpt FROM items WHERE lang=%s ORDER BY id LIMIT 1000", (lang,)
            ).fetchall()
        centres[lang] = get_embedder().raw([item_text(r) for r in rows]).mean(axis=0)
        print(lang, len(rows), "items")
    np.savez(CENTRES, **centres)
    close_db()


if __name__ == "__main__":
    main()
