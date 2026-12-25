"""Measure "same story?" decisions against hand labels. Owned by Role 2.

Input: evals/pairs.csv (from export_pairs.py, `same` column filled with 1/0).
Output: precision / recall / F1 per threshold, overall and for cross-language pairs,
so you can pick sim_auto_merge / sim_ask_llm with numbers instead of guesses.

Usage:
  python -m evals.eval_cluster                 # similarity only (free)
  python -m evals.eval_cluster --llm           # also score the LLM judge on the middle band
Paste the result table into docs/ai-log.md with the date and PROMPT_VERSION.
"""

import argparse
import csv
from pathlib import Path

from app.config import get_settings
from app.db import session
from app.pipeline.cluster import judge_same_story
from app.pipeline.embed import get_embedder, item_text
from app.pipeline.prompts import PROMPT_VERSION

PAIRS = Path(__file__).with_name("pairs.csv")


def prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def score(preds: list[bool], gold: list[bool]) -> tuple[float, float, float]:
    tp = sum(p and g for p, g in zip(preds, gold, strict=True))
    fp = sum(p and not g for p, g in zip(preds, gold, strict=True))
    fn = sum(g and not p for p, g in zip(preds, gold, strict=True))
    return prf(tp, fp, fn)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="score the LLM judge (costs tokens)")
    s = get_settings()
    ap.add_argument("--band", nargs=2, type=float, default=[s.sim_ask_llm, s.sim_auto_merge])
    args = ap.parse_args()

    rows = [r for r in csv.DictReader(PAIRS.open(encoding="utf-8")) if r["same"].strip()]
    if not rows:
        raise SystemExit(f"No labelled rows in {PAIRS}")

    ids = sorted({int(r["item_a"]) for r in rows} | {int(r["item_b"]) for r in rows})
    with session() as conn:
        found = conn.execute("SELECT * FROM items WHERE id = ANY(%s)", (ids,)).fetchall()
    items = {r["id"]: r for r in found}
    order = list(items)
    index = {iid: k for k, iid in enumerate(order)}
    emb = get_embedder()
    vectors = emb.embed([item_text(items[i]) for i in order], [items[i]["lang"] for i in order])
    sims = vectors @ vectors.T

    gold = [r["same"].strip() == "1" for r in rows]
    sim = [float(sims[index[int(r["item_a"])], index[int(r["item_b"])]]) for r in rows]
    cross = [r["lang_pair"] in ("am-en", "en-am") for r in rows]

    print(f"model={emb.name} prompt={PROMPT_VERSION}")
    print(f"pairs={len(rows)} positives={sum(gold)} cross-lang={sum(cross)}")
    print("\nthreshold  P     R     F1   | cross-lang P   R     F1")
    for t in [x / 100 for x in range(20, 100, 5)]:
        preds = [s >= t for s in sim]
        p, r, f = score(preds, gold)
        cp, cr, cf = score([x for x, c in zip(preds, cross, strict=True) if c],
                           [g for g, c in zip(gold, cross, strict=True) if c])
        print(f"  {t:.2f}    {p:.2f}  {r:.2f}  {f:.2f} |            {cp:.2f}  {cr:.2f}  {cf:.2f}")

    if args.llm:
        lo, hi = args.band
        preds = []
        for r, score_ in zip(rows, sim, strict=True):
            if score_ >= hi:
                preds.append(True)
            elif score_ >= lo:
                preds.append(judge_same_story([items[int(r["item_a"])]], [items[int(r["item_b"])]]))
            else:
                preds.append(False)
        p, r_, f = score(preds, gold)
        print(f"\nsim>= {hi} auto + LLM judge in [{lo},{hi}):  P={p:.2f} R={r_:.2f} F1={f:.2f}")


if __name__ == "__main__":
    main()
