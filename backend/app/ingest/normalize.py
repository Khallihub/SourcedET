"""Turn anything we fetch into one shape. Every fetcher returns list[RawItem]."""

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from dateutil import parser as dateparser

ETHIOPIC = re.compile(r"[\u1200-\u137F]")
LATIN = re.compile(r"[A-Za-z]")
TAGS = re.compile(r"<[^>]+>")
SPACES = re.compile(r"\s+")
# Phone numbers must never reach the UI (brief rule 4: protect people).
PHONE = re.compile(r"(?:\+?251|0)\s?9[\d\s-]{7,10}\d")

EXCERPT_MAX = 400  # chars — a teaser, not the article (brief: respect publishers)


@dataclass
class RawItem:
    source_id: str
    url: str
    title: str
    excerpt: str
    published_at: str  # ISO-8601 UTC
    lang: str


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    text = html.unescape(TAGS.sub(" ", text))
    text = PHONE.sub("[phone removed]", text)
    return SPACES.sub(" ", text).strip()


def make_excerpt(text: str | None) -> str:
    text = clean_text(text)
    if len(text) <= EXCERPT_MAX:
        return text
    cut = text[:EXCERPT_MAX].rsplit(" ", 1)[0]
    return cut + "…"


def detect_lang(text: str, default: str = "en") -> str:
    """Cheap script-based detection: good enough to route Amharic vs English."""
    am = len(ETHIOPIC.findall(text))
    en = len(LATIN.findall(text))
    if am == 0 and en == 0:
        return default
    if am > en * 2:
        return "am"
    if en > am * 2:
        return "en"
    return "mixed"


def to_utc_iso(value: str | datetime | None) -> str:
    if value is None or value == "":
        dt = datetime.now(UTC)
    elif isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = dateparser.parse(value)
        except (ValueError, OverflowError):
            dt = datetime.now(UTC)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
