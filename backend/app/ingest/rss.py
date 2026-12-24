"""RSS / Atom fetcher."""

import calendar
from datetime import UTC, datetime

import feedparser
import httpx

from app.ingest.filters import skip_reason
from app.ingest.normalize import RawItem, clean_text, detect_lang, make_excerpt, to_utc_iso

USER_AGENT = "ZenaNewsBot/0.1 (+hackathon prototype; headline+link only)"


def _entry_date(entry) -> str:
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            return to_utc_iso(datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC))
    return to_utc_iso(entry.get("published") or entry.get("updated"))


def fetch_rss(source_id: str, url: str, lang: str, client: httpx.Client) -> list[RawItem]:
    resp = client.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    if feed.bozo and not feed.entries:
        raise ValueError(f"unparseable feed: {feed.bozo_exception}")

    items: list[RawItem] = []
    for entry in feed.entries:
        link = entry.get("link")
        title = clean_text(entry.get("title"))
        if not link or not title:
            continue
        excerpt = make_excerpt(entry.get("summary") or entry.get("description"))
        if skip_reason(title, f"{title} {excerpt}"):
            continue
        items.append(
            RawItem(
                source_id=source_id,
                url=link,
                title=title,
                excerpt=excerpt,
                published_at=_entry_date(entry),
                lang=detect_lang(f"{title} {excerpt}", default=lang),
            )
        )
    return items
