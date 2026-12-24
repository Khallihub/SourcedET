"""Different views on a disputed story: who supports it, who opposes it, and where they said so.

the story's search words -> our own reports + the search of trusted outlets (voices.yaml)
-> the closest ones -> AI names the decision in dispute and lists the views stated on it
-> plain checks + a second AI reads each stance for itself -> shown only if both agree and
someone is for the decision and someone against it. Events, such as a drought, have no sides.
-> a draft, which readers see only after an admin has read and approved it.

Article text is read for this step only. We keep one sentence per view and the link.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus, urlsplit

import httpx
import yaml
from bs4 import BeautifulSoup

from app import runtime
from app.db import session
from app.ingest import fetch
from app.ingest.normalize import ETHIOPIC, clean_text, to_utc_iso
from app.ingest.rss import parse_feed
from app.pipeline import prompts
from app.pipeline.embed import get_embedder
from app.pipeline.language import language_problem
from app.pipeline.llm import AIUnavailable, ai_off_reason, call_json
from app.pipeline.summarize import audit

log = logging.getLogger("zena.views")
VOICES_FILE = Path(__file__).with_name("voices.yaml")
MAX_AGE = timedelta(days=45)
MAX_REPORTS = 16
PER_OUTLET = 2
TEXT_MAX = 2500  # characters of an article the AI may read; never stored
MIN_SIMILARITY = 0.15
STORIES_PER_CYCLE = 4
QUICK = 12  # seconds for one page: a slow site is left out, the others still count


@dataclass
class Report:
    publisher: str
    kind: str
    title: str
    excerpt: str
    url: str
    lang: str
    published_at: datetime
    text: str = ""


@lru_cache
def voices() -> dict:
    return yaml.safe_load(VOICES_FILE.read_text(encoding="utf-8"))


def kind_of(publisher: str) -> str:
    return voices()["known"].get(publisher, "local")


def _when(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _search_outlet(client: httpx.Client, voice: dict, words: str) -> list[Report]:
    url = voice["url"].replace("{q}", quote_plus(words))
    items = parse_feed("search", fetch.get(client, url, once_within=QUICK).content, voice["lang"])
    return [
        Report(voice["publisher"], voice["kind"], i.title, i.excerpt, i.url, i.lang,
               _when(i.published_at))
        for i in items
    ]


def _search_gdelt(client: httpx.Client, words: str) -> list[Report]:
    query = quote_plus(f"ethiopia {words}")
    url = (
        f"https://api.gdeltproject.org/api/v2/doc/doc?query={query}"
        "&mode=artlist&format=json&maxrecords=100&timespan=30d&sort=hybridrel"
    )
    out = []
    for a in fetch.get(client, url, once_within=QUICK).json().get("articles", []):
        host = a["domain"].removeprefix("www.")
        known = next(
            (v for d, v in voices()["gdelt"].items() if host == d or host.endswith(f".{d}")), None
        )
        if known and a["language"] == "English" and urlsplit(a["url"]).scheme == "https":
            at = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            title = clean_text(a["title"])
            out.append(Report(known["publisher"], known["kind"], title, "", a["url"], "en", at))
    return out


def search(client: httpx.Client, words: dict[str, str]) -> list[Report]:
    """Ask every trusted outlet. One that does not answer is simply left out."""
    jobs = [(_search_outlet, v, words[v["lang"]]) for v in voices()["search"] if words[v["lang"]]]

    def run(job) -> list[Report]:
        try:
            if job is None:
                return _search_gdelt(client, words["en"]) if words["en"] else []
            find, voice, query = job
            return find(client, voice, query)
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            where = "GDELT" if job is None else job[1]["publisher"]
            log.info("no search results from %s: %s", where, type(exc).__name__)
            return []

    with ThreadPoolExecutor(6) as pool:
        return [r for found in pool.map(run, [*jobs, None]) for r in found]


def _own_reports(story_id: int, vec) -> tuple[list[Report], list[Report]]:
    """(the story's own reports, close reports we hold under other stories)"""
    select = """SELECT s.publisher, i.title, i.excerpt, i.url, i.lang, i.published_at
                FROM items i JOIN sources s ON s.id=i.source_id
                JOIN story_items si ON si.item_id=i.id JOIN stories st ON st.id=si.story_id"""
    with session() as conn:
        inside = conn.execute(
            f"{select} WHERE st.id=%s ORDER BY i.published_at DESC LIMIT 4", (story_id,)
        ).fetchall()
        near = conn.execute(
            f"""{select} WHERE st.id<>%s AND st.is_news AND NOT st.hidden
                AND i.embedding_model=%s AND i.published_at > now() - %s
                ORDER BY i.embedding <=> %s LIMIT 12""",
            (story_id, get_embedder().name, MAX_AGE, vec),
        ).fetchall()
    return tuple(
        [Report(r["publisher"], kind_of(r["publisher"]), r["title"], r["excerpt"], r["url"],
                r["lang"], r["published_at"]) for r in rows]
        for rows in (inside, near)
    )


def _names_it(title: str, words: str) -> bool:
    """Does the headline hold one of the search words? Compared without endings."""
    return any(w[:5].casefold() in title.casefold() for w in words.split() if len(w) >= 4)


def choose(vec, inside: list[Report], found: list[Report], words: str = "") -> list[Report]:
    """The story's own reports, then the best of each other outlet in turn.

    Closeness alone would pick the reports that sound like the story, which is one side again.
    So every outlet gets its turn, and state media at most two places.
    """
    now = datetime.now(UTC)
    seen = {r.url for r in inside}
    fresh = []
    for r in found:
        if r.url not in seen and now - r.published_at <= MAX_AGE:
            seen.add(r.url)
            fresh.append(r)
    if not fresh:
        return inside
    vectors = get_embedder().embed([f"{r.title}\n{r.excerpt}" for r in fresh],
                                   [r.lang for r in fresh])
    outlets: dict[tuple, list] = {}
    for closeness, r in zip((vectors @ vec).tolist(), fresh, strict=True):
        named = _names_it(r.title, words)
        if named or closeness >= MIN_SIMILARITY:
            key = "state" if r.kind == "state" else (r.publisher, r.lang)
            outlets.setdefault(key, []).append((closeness + 0.2 * named, r))
    out = list(inside)
    for turn in range(PER_OUTLET):
        best = [sorted(rs, key=lambda x: -x[0])[turn] for rs in outlets.values() if len(rs) > turn]
        out += [r for _, r in sorted(best, key=lambda x: -x[0])]
    return out[:MAX_REPORTS]


def _read(client: httpx.Client, report: Report) -> None:
    """The opening of the article, in memory only. Without it the excerpt has to do."""
    if urlsplit(report.url).hostname == "t.me":
        return
    try:
        page = BeautifulSoup(fetch.get(client, report.url, once_within=QUICK).text, "html.parser")
    except (httpx.HTTPError, ValueError):
        return
    body = page.find("article") or page
    paragraphs = [clean_text(p.get_text(" ")) for p in body.find_all("p")]
    report.text = " ".join(p for p in paragraphs if len(p) > 60)[:TEXT_MAX]


def _render(reports: list[Report]) -> str:
    return prompts.render_items([
        {"id": n, "source_name": r.publisher, "lang": r.lang, "published_at": r.published_at.date(),
         "title": r.title, "excerpt": r.text or r.excerpt}
        for n, r in enumerate(reports, 1)
    ])


def extract(story: dict, reports: list[Report]) -> list[dict]:
    """Checked views, or [] when the reports hold no real disagreement."""
    block = _render(reports)
    about = f"<story>{prompts.escape(story['title_en'] + chr(10) + story['summary_en'])}</story>"
    draft = call_json("views", prompts.VIEWS_SYSTEM, f"{about}\n\n{block}", prompts.VIEWS_SCHEMA)
    if draft is None or not draft["decision"].strip():
        return []  # an event has no sides, only a decision has
    good = []
    for v in draft["views"]:
        problem = None
        if not 1 <= v["item_id"] <= len(reports):
            problem = "names a report that does not exist"
        for name in ("holder_en", "holder_am", "view_en", "view_am"):
            if not v[name].strip():
                problem = f"{name} is empty"
            is_name = name == "holder_am" and v[name] in block  # "Capital" stays "Capital"
            if not is_name:
                problem = problem or language_problem(v[name], name[-2:], block)
        # An outlet speaking for itself is a commentator, whatever the AI calls it.
        if not problem:
            outlet = reports[v["item_id"] - 1].publisher.casefold()
            if outlet in v["holder_en"].casefold():
                v["group"] = "commentators"
        if problem:
            audit("views", story["id"], {"problem": problem, "draft": v}, "view left out")
        else:
            good.append(v)
    if not _disagree(good):
        return []
    # The checker is not told the stance: shown a wrong label, it tends to agree with it.
    listed = "\n".join(
        f'<view number="{n}" item_id="{v["item_id"]}" group="{v["group"]}">'
        f"{prompts.escape(v['holder_en'])}: {prompts.escape(v['view_en'])}\n"
        f"{prompts.escape(v['holder_am'])}: {prompts.escape(v['view_am'])}</view>"
        for n, v in enumerate(good, 1)
    )
    decision = f"<decision>{prompts.escape(draft['decision'])}</decision>"
    check = call_json("views_check", prompts.VIEWS_CHECK_SYSTEM,
                      f"{about}\n{decision}\n\n{block}\n\n{listed}", prompts.VIEWS_CHECK_SCHEMA)
    if check is None:
        return []
    verdicts = {c["number"]: c for c in check["checked"]}
    kept = []
    for n, v in enumerate(good, 1):
        found = verdicts.get(n, {"stance": "none", "problem": "not checked"})
        problem = found["problem"].strip()
        if not problem and found["stance"] != v["stance"]:
            problem = f"stance is {v['stance']}, the checker reads {found['stance']}"
        if problem:
            issue = {"unsupported_claims": [problem], "decision": draft["decision"], "draft": v}
            audit("views", story["id"], issue, "view left out")
        else:
            kept.append(v)
    kept = _balance(kept)
    return kept if _disagree(kept) else []


def _balance(views: list[dict]) -> list[dict]:
    """At most one view per group and position, so no side wins by being quoted more often."""
    first = {}
    for v in views:
        first.setdefault((v["group"], v["stance"]), v)
    return sorted(first.values(), key=lambda v: prompts.STANCES.index(v["stance"]))


def _disagree(views: list[dict]) -> bool:
    """Someone for and someone against. One side alone would mislead more than showing nothing."""
    return {"supports", "opposes"} <= {v["stance"] for v in views}


def find_views(story: dict, client: httpx.Client) -> tuple[list[dict], list[Report]]:
    text = f"{story['title_en']}\n{story['summary_en']}"
    vec = get_embedder().embed([text], ["en"])[0]
    am = story["search_am"] if ETHIOPIC.search(story["search_am"] or "") else ""
    inside, near = _own_reports(story["id"], vec)
    found = near + search(client, {"en": story["search_en"], "am": am})
    reports = choose(vec, inside, found, f"{story['search_en']} {am}")
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda r: _read(client, r), reports))
    return extract(story, reports), reports


def _save(story_id: int, views: list[dict], reports: list[Report]) -> None:
    """Keep them as a draft for an admin. What readers see now stays, also when nothing is found."""
    with session() as conn:
        conn.execute("SELECT 1 FROM stories WHERE id=%s FOR UPDATE", (story_id,))
        conn.execute("DELETE FROM story_views WHERE story_id=%s AND NOT approved", (story_id,))
        for n, v in enumerate(views):
            r = reports[v["item_id"] - 1]
            conn.execute(
                """INSERT INTO story_views (story_id, position, holder_group, stance, holder_en,
                       holder_am, view_en, view_am, publisher, kind, title, url, published_at)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (story_id, n, v["group"], v["stance"], v["holder_en"], v["holder_am"],
                 v["view_en"], v["view_am"], r.publisher, r.kind, r.title, r.url,
                 to_utc_iso(r.published_at)),
            )
        conn.execute(
            "UPDATE stories SET views_status=%s, views_forced=false, views_at=now() WHERE id=%s",
            ("ok" if views else "empty", story_id),
        )


def run_views() -> dict[str, int]:
    stats = {"ok": 0, "empty": 0, "pending": 0}
    if ai_off_reason() or not runtime.load().show_views:
        return stats
    with session() as conn:
        work = conn.execute(
            """SELECT id, title_en, summary_en, search_en, search_am FROM stories
               WHERE views_status='pending' AND summary_status='ok' AND search_en IS NOT NULL
                 AND is_news AND NOT hidden
               ORDER BY views_forced DESC, updated_at DESC LIMIT %s""",
            (STORIES_PER_CYCLE,),
        ).fetchall()
    with httpx.Client(timeout=8) as client:
        for story in work:
            try:
                views, reports = find_views(story, client)
            except AIUnavailable:
                stats["pending"] += 1
                continue
            _save(story["id"], views, reports)
            stats["ok" if views else "empty"] += 1
    log.info("views: %s", stats)
    return stats
