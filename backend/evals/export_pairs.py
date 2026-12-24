"""Export candidate item pairs from the DB for hand-labelling.

Samples across the similarity range (not just the top), and forces some Amharic<->English
pairs in, so the labelled set measures the hard cases too.

Usage: python -m evals.export_pairs --n 150 > evals/pairs_to_label.csv
Then fill the `same` column with 1/0 and save as evals/pairs.csv.
"""

import argparse
import csv
import random
import sys

from app.config import get_settings
from app.db import session
from app.pipeline.embed import get_embedder, item_text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    random.seed(args.seed)

    with session() as conn:
        rows = conn.execute(
            """SELECT i.id, s.publisher, i.title, i.excerpt, i.lang, i.published_at
               FROM items i JOIN sources s ON s.id=i.source_id
               ORDER BY i.published_at DESC LIMIT 600"""
        ).fetchall()
    vectors = get_embedder().embed([item_text(r) for r in rows], [r["lang"] for r in rows])
    sims = vectors @ vectors.T
    lo, hi = get_settings().sim_ask_llm, get_settings().sim_auto_merge

    pairs = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if rows[i]["publisher"] != rows[j]["publisher"]:
                pairs.append((float(sims[i, j]), i, j))
    pairs.sort(reverse=True)

    # Stratify: top band, middle band, random rest, plus cross-language pairs.
    n = args.n
    chosen = pairs[: n // 3]
    middle = [p for p in pairs if lo <= p[0] < hi]
    chosen += random.sample(middle, min(len(middle), n // 3))
    cross = [p for p in pairs if {rows[p[1]]["lang"], rows[p[2]]["lang"]} == {"am", "en"}]
    chosen += random.sample(cross, min(len(cross), n - len(chosen)))
    seen, unique = set(), []
    for p in chosen:
        if (p[1], p[2]) not in seen:
            seen.add((p[1], p[2]))
            unique.append(p)

    w = csv.writer(sys.stdout)
    w.writerow(["item_a", "item_b", "lang_pair", "baseline_sim", "title_a", "title_b", "same"])
    for sim, i, j in unique:
        a, b = rows[i], rows[j]
        w.writerow([a["id"], b["id"], f"{a['lang']}-{b['lang']}", f"{sim:.3f}",
                    a["title"], b["title"], ""])


if __name__ == "__main__":
    main()
