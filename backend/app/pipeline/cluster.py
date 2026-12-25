"""Group items that report the same event into stories.

For each new item (oldest first), pgvector finds the closest items already in a story:
  similarity >= sim_auto_merge                  -> join that story ("auto")
  sim_ask_llm <= similarity < sim_auto_merge    -> ask the LLM judge ("llm")
  otherwise, or the judge says no                -> start a new story ("seed")
When the judge cannot be asked, the report starts alone and is judged again in a later cycle.

Then run_joining() compares the stories themselves. Two early reports can lead with different parts
of one statement and start two stories; later reports show that they are one.

An outlet that reports one issue many times, by asking different people, gets one story too. Its
own headlines look alike by habit, so there the judge always decides, however close they are.

Design choice: when unsure we keep items apart. A duplicate story costs the reader a
scroll; a wrong merge puts false information under a real outlet's name.
"""

import logging
import time
from html import escape

from app import runtime
from app.db import session
from app.pipeline import prompts
from app.pipeline.embed import get_embedder
from app.pipeline.llm import AIUnavailable, ai_off_reason, call_json, out_of_models

log = logging.getLogger("zena.cluster")
MAX_CANDIDATES = 5  # stories one report is compared with; a busy subject has many close ones
REPORTS_SHOWN = 4  # of one story, to the judge
JOIN_DAYS = 3  # stories with reports this new are compared with each other
JOINS_PER_CYCLE = 25  # questions to the judge
JOIN_MIN = 0.35  # the closest reports of two stories; one story has at least one such pair
SAME_OUTLET_MIN = 0.35  # below this, two reports of one outlet share style rather than subject


RETRY_SECONDS = (20, 60)


def judge_same_story(a: list[dict], b: list[dict]) -> bool | None:
    """Do two groups of reports belong together? None when the AI cannot be asked now."""

    def block(tag: str, reports: list[dict]) -> str:
        items = "\n".join(
            f'<item lang="{it["lang"]}" published="{it["published_at"]}">\n'
            f"{escape(it['title'])}\n{escape(it['excerpt'])}\n</item>"
            for it in reports
        )
        return f'<group id="{tag}">\n{items}\n</group>'

    user = f"Do these two groups belong to the same story?\n{block('A', a)}\n{block('B', b)}"
    for pause in (*RETRY_SECONDS, None):
        try:
            out = call_json(
                "same_story", prompts.SAME_STORY_SYSTEM, user, prompts.SAME_STORY_SCHEMA
            )
            return bool(out and out["same_event"] and out["confidence"] != "low")
        except AIUnavailable:
            # A busy moment is worth waiting out. Switched off or used up for the day is not.
            if pause is None or ai_off_reason() or out_of_models("same_story"):
                return None
            time.sleep(pause)


def _candidates(conn, item: dict, model: str, s: runtime.RuntimeSettings) -> list[dict]:
    """Closest already-grouped items, one per story."""
    rows = conn.execute(
        """SELECT i.id, i.title, i.excerpt, i.lang, i.published_at, si.story_id,
                  src.publisher = %(publisher)s AS same_outlet,
                  1 - (i.embedding <=> %(vec)s) AS sim
           FROM items i
           JOIN story_items si ON si.item_id = i.id
           JOIN sources src ON src.id = i.source_id
           WHERE i.embedding_model = %(model)s AND i.id <> %(id)s
             AND i.published_at BETWEEN %(at)s - make_interval(hours => %(hours)s)
                                    AND %(at)s + make_interval(hours => %(hours)s)
             AND NOT EXISTS (SELECT 1 FROM story_pairs p WHERE p.by_admin  -- split by a person
                             AND p.a = least(si.story_id, %(own)s)
                             AND p.b = greatest(si.story_id, %(own)s))
           ORDER BY i.embedding <=> %(vec)s
           LIMIT 60""",
        {
            "vec": item["embedding"],
            "id": item["id"],
            "publisher": item["publisher"],
            "own": item["own_story"],
            "model": model,
            "at": item["published_at"],
            "hours": s.cluster_window_hours,
        },
    ).fetchall()
    best: dict[int, dict] = {}
    for r in rows:
        floor = max(s.sim_ask_llm, SAME_OUTLET_MIN) if r["same_outlet"] else s.sim_ask_llm
        if r["sim"] >= floor:
            best.setdefault(r["story_id"], r)
    return list(best.values())[:MAX_CANDIDATES]


def _reports(conn, story_id: int, vec) -> list[dict]:
    """The reports of a story that are closest to what it is compared with, oldest first."""
    rows = conn.execute(
        """SELECT i.title, i.excerpt, i.lang, i.published_at
           FROM story_items si JOIN items i ON i.id = si.item_id
           WHERE si.story_id=%s ORDER BY i.embedding <=> %s LIMIT %s""",
        (story_id, vec, REPORTS_SHOWN),
    ).fetchall()
    return sorted(rows, key=lambda r: r["published_at"])


def _remember_different(conn, one: int, other: int) -> None:
    """So the judge is not asked again until the two have twice as many reports."""
    conn.execute(
        """INSERT INTO story_pairs (a, b, reports)
           SELECT least(%(x)s, %(y)s), greatest(%(x)s, %(y)s), count(*)
           FROM story_items WHERE story_id IN (%(x)s, %(y)s)
           HAVING count(DISTINCT story_id) = 2
           ON CONFLICT (a, b) DO UPDATE SET reports=excluded.reports""",
        {"x": one, "y": other},
    )


def _join(conn, keep: int, drop: int, sim: float) -> None:
    """Move every report of one story into another. The old link leads to the new story."""
    ids = {"keep": keep, "drop": drop, "sim": sim}
    conn.execute(
        """UPDATE story_items SET story_id=%(keep)s, undecided=false,
                  similarity=coalesce(similarity, %(sim)s),
                  method=CASE WHEN method='seed' THEN 'llm' ELSE method END
           WHERE story_id=%(drop)s""",
        ids,
    )
    conn.execute(  # what an admin split stays split
        """INSERT INTO story_pairs (a, b, reports, by_admin)
           SELECT least(other, %(keep)s), greatest(other, %(keep)s), reports, true
           FROM (SELECT CASE WHEN a=%(drop)s THEN b ELSE a END AS other, reports
                 FROM story_pairs WHERE by_admin AND %(drop)s IN (a, b)) p
           WHERE other <> %(keep)s
           ON CONFLICT (a, b) DO UPDATE SET by_admin=true""",
        ids,
    )
    conn.execute("UPDATE story_moves SET story_id=%(keep)s WHERE story_id=%(drop)s", ids)
    conn.execute("INSERT INTO story_moves (old_id, story_id) VALUES (%(drop)s, %(keep)s)", ids)
    conn.execute(
        """UPDATE stories SET summary_status='pending', tone=NULL,
                  updated_at=greatest(updated_at, (SELECT updated_at FROM stories
                                                   WHERE id=%(drop)s))
           WHERE id=%(keep)s""",
        ids,
    )
    conn.execute("DELETE FROM stories WHERE id=%(drop)s", ids)


def _assign(
    item: dict, match: dict | None, method: str, undecided: bool, different: list[int]
) -> None:
    """different: the stories the judge said this report does not belong to."""
    with session() as conn:
        # A report judged again already has a story of its own.
        old = conn.execute(
            "SELECT story_id FROM story_items WHERE item_id=%s", (item["id"],)
        ).fetchone()
        if old and not match:
            conn.execute(
                "UPDATE story_items SET undecided=%s WHERE item_id=%s", (undecided, item["id"])
            )
            for other in different:
                _remember_different(conn, old["story_id"], other)
            return
        if old:
            _join(conn, match["story_id"], old["story_id"], match["sim"])
            return
        if match:
            story_id = match["story_id"]
            conn.execute(
                """UPDATE stories SET summary_status='pending', tone=NULL,
                          updated_at=greatest(updated_at, %s) WHERE id=%s""",
                (item["published_at"], story_id),
            )
        else:
            story_id = conn.execute(
                "INSERT INTO stories (headline, updated_at) VALUES (%s, %s) RETURNING id",
                (item["title"], item["published_at"]),
            ).fetchone()["id"]
        conn.execute(
            """INSERT INTO story_items (story_id, item_id, similarity, method, undecided)
               VALUES (%s,%s,%s,%s,%s)""",
            (story_id, item["id"], match["sim"] if match else None, method, undecided),
        )
        for other in different:
            _remember_different(conn, story_id, other)


def _work(conn, model: str, limit: int) -> list[dict]:
    """New reports, and those still alone in their story because the AI could not be asked."""
    return conn.execute(
        """SELECT i.*, src.publisher, own.story_id AS own_story
           FROM items i JOIN sources src ON src.id = i.source_id
           LEFT JOIN story_items own ON own.item_id = i.id
           WHERE i.embedding_model = %s
             AND (own.item_id IS NULL
                  OR (own.undecided AND i.published_at > now() - interval '3 days'
                      AND NOT EXISTS (SELECT 1 FROM story_items x WHERE x.story_id = own.story_id
                                      AND x.item_id <> i.id)))
           ORDER BY own.item_id IS NOT NULL, i.published_at LIMIT %s""",
        (model, limit),
    ).fetchall()


def run_clustering(limit: int = 500) -> dict[str, int]:
    s = runtime.load()
    model = get_embedder().name
    stats = {"auto": 0, "llm": 0, "seed": 0}
    with session() as conn:
        work = _work(conn, model, limit)

    for item in work:
        if item["own_story"] and (ai_off_reason() or out_of_models("same_story")):
            break  # the rest was judged as far as possible before
        with session() as conn:
            alone = item["own_story"] is None or conn.execute(
                "SELECT count(*) = 1 AS yes FROM story_items WHERE story_id=%s",
                (item["own_story"],),
            ).fetchone()["yes"]
            candidates = _candidates(conn, item, model, s)
        if not alone:
            continue  # another report joined it a moment ago
        match, method, undecided, different = None, "seed", False, []
        for cand in candidates:  # best first; no transaction is open during LLM calls
            if cand["sim"] >= s.sim_auto_merge and not cand["same_outlet"]:
                match, method = cand, "auto"
            else:
                with session() as conn:
                    reports = _reports(conn, cand["story_id"], item["embedding"])
                same = judge_same_story([item], reports)
                undecided = undecided or same is None
                if same is False:
                    different.append(cand["story_id"])
                if same:
                    match, method = cand, "llm"
            if match:
                break
        _assign(item, match, method, undecided and match is None, different)
        if item["own_story"] is None or match:
            stats[method] += 1

    log.info("clustering: %s", stats)
    return stats


def _pairs(conn, model: str, s: runtime.RuntimeSettings) -> list[dict]:
    """Close stories that were never compared, or that have doubled since. Closest first."""
    return conn.execute(
        """WITH recent AS MATERIALIZED (
               SELECT st.id AS story, i.id AS item, i.embedding, i.published_at,
                      count(*) OVER (PARTITION BY st.id) AS reports,
                      EXISTS (SELECT 1 FROM story_views v
                              WHERE v.story_id = st.id AND v.approved) AS approved
               FROM stories st JOIN story_items si ON si.story_id = st.id
               JOIN items i ON i.id = si.item_id
               WHERE st.is_news AND NOT st.hidden AND i.embedding_model = %(model)s
                 AND st.updated_at > now() - make_interval(days => %(days)s)
           ), close AS (
               SELECT DISTINCT ON (x.story, y.story) x.story AS a, y.story AS b,
                      x.approved AS a_approved, y.approved AS b_approved,
                      x.reports + y.reports AS reports, x.embedding AS a_vec, y.embedding AS b_vec,
                      1 - (x.embedding <=> y.embedding) AS sim
               FROM recent x JOIN recent y ON x.story < y.story
                AND y.published_at BETWEEN x.published_at - make_interval(hours => %(hours)s)
                                       AND x.published_at + make_interval(hours => %(hours)s)
                AND 1 - (x.embedding <=> y.embedding) >= %(floor)s
               ORDER BY x.story, y.story, sim DESC
           )
           SELECT close.* FROM close LEFT JOIN story_pairs p ON p.a = close.a AND p.b = close.b
           WHERE (p.a IS NULL OR (NOT p.by_admin AND close.reports >= 2 * p.reports))
             AND NOT (a_approved AND b_approved)  -- a person read both, so a person joins them
           ORDER BY sim DESC LIMIT %(limit)s""",
        {"model": model, "days": JOIN_DAYS, "hours": s.cluster_window_hours,
         "floor": max(s.sim_ask_llm, JOIN_MIN), "limit": JOINS_PER_CYCLE},
    ).fetchall()


def run_joining() -> int:
    """Join stories that turned out to be one. Returns how many disappeared into another."""
    if ai_off_reason() or out_of_models("same_story"):
        return 0
    s = runtime.load()
    with session() as conn:
        pairs = _pairs(conn, get_embedder().name, s)
    gone: set[int] = set()
    for p in pairs:
        if gone & {p["a"], p["b"]}:
            continue  # the joined story is compared in the next cycle
        with session() as conn:
            reports = _reports(conn, p["a"], p["b_vec"]), _reports(conn, p["b"], p["a_vec"])
        if not all(reports):
            continue  # an admin removed one meanwhile
        same = judge_same_story(*reports)
        if same is None:
            break
        with session() as conn:
            left = conn.execute(
                "SELECT id FROM stories WHERE id IN (%s, %s) AND NOT hidden FOR UPDATE",
                (p["a"], p["b"]),
            ).fetchall()
            if len(left) < 2:
                continue
            if same:
                # The older one stays, unless only the newer one has views a person approved.
                keep, drop = (p["b"], p["a"]) if p["b_approved"] else (p["a"], p["b"])
                _join(conn, keep, drop, p["sim"])
                gone.add(drop)
            else:
                _remember_different(conn, p["a"], p["b"])
    log.info("joined %d stories after %d comparisons", len(gone), len(pairs))
    return len(gone)
