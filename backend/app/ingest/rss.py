"""Read RSS and Atom feeds."""

import calendar
from datetime import UTC, datetime

import feedparser
from bs4 import BeautifulSoup

from app.ingest.filters import skip_reason
from app.ingest.normalize import (
    RawItem,
    clean_text,
    detect_lang,
    image_link,
    make_excerpt,
    to_utc_iso,
)


def _entry_date(entry) -> str:
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            return to_utc_iso(datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC))
    return to_utc_iso(entry.get("published") or entry.get("updated"))


def _entry_image(entry) -> str | None:
    """The picture the feed offers: a media tag, an attachment, or the first one in the text."""
    media = entry.get("media_content", []) + entry.get("media_thumbnail", [])
    for m in media + entry.get("enclosures", []):
        kind = m.get("type") or m.get("medium") or "image"
        if kind.startswith("image") and (link := image_link(m.get("url") or m.get("href"))):
            return link
    bodies = [c.get("value", "") for c in entry.get("content", [])] + [entry.get("summary", "")]
    for img in BeautifulSoup(" ".join(bodies), "html.parser").find_all("img", src=True):
        tiny = img.get("width") in ("0", "1") or img.get("height") in ("0", "1")  # a tracker
        if not tiny and (link := image_link(img["src"])):
            return link
    return None


def parse_feed(source_id: str, content: bytes, lang: str) -> list[RawItem]:
    feed = feedparser.parse(content)
    if feed.bozo and not feed.entries:
        raise ValueError(f"unparseable feed: {feed.bozo_exception}")

    items: list[RawItem] = []
    for entry in feed.entries:
        link = entry.get("link")
        title = clean_text(entry.get("title"))
        if not str(link).startswith(("http://", "https://")) or not title:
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
                image=_entry_image(entry),
            )
        )
    return items
