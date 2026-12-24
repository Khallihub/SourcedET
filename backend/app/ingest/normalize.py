"""Turn anything we fetch into one shape. Every fetcher returns list[RawItem]."""

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

from dateutil import parser as dateparser

ETHIOPIC = re.compile(r"[\u1200-\u137F]")
LATIN = re.compile(r"[A-Za-z]")
TAGS = re.compile(r"<[^>]+>")
SPACES = re.compile(r"\s+")
# Phone numbers must never reach the UI (brief rule 4: protect people).
# Mobiles (09, 07) and landlines (011 and the other area codes), written locally or with 251.
# Exactly nine digits after the prefix, so prices, years and reference numbers stay.
_GAP = r"[\s.()/-]{0,2}"
PHONE = re.compile(
    rf"(?<![\d.,])(?:(?:\+|00)?251{_GAP}(?:0{_GAP})?|\(?0\s?(?=[79])|\(?0)[1-579](?:{_GAP}\d){{8}}(?!\d)"
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

EXCERPT_MAX = 400  # chars — a teaser, not the article (brief: respect publishers)


@dataclass
class RawItem:
    source_id: str
    url: str
    title: str
    excerpt: str
    published_at: str  # ISO-8601 UTC
    lang: str
    image: str | None = None  # a link to the outlet's own picture; we never copy it


def image_link(url: str | None, base: str = "") -> str | None:
    """A picture address we can show, or None. Only https: the app itself is on https."""
    url = urljoin(base, (url or "").strip())
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    ok = parts.scheme == "https" and "." in (parts.hostname or "") and len(url) <= 1000
    return url if ok and not re.search(r"[\s\"'<>\\]", url) else None


def hide_contacts(text: str) -> str:
    return EMAIL.sub("[email removed]", PHONE.sub("[phone removed]", text))


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    # NFKC turns styled letters (bold "𝗘𝘁𝗵𝗶𝗼") into plain ones, so search and matching work.
    text = unicodedata.normalize("NFKC", html.unescape(TAGS.sub(" ", text)))
    text = hide_contacts(text)
    return SPACES.sub(" ", text).strip()


def content_hash(publisher: str, title: str) -> str:
    """Same outlet + same words = same post, whatever the punctuation or styling."""
    words = re.sub(r"[\W_]+", " ", unicodedata.normalize("NFKC", title).casefold()).strip()
    return hashlib.sha256(f"{publisher}|{words}".encode()).hexdigest()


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
    dt = min(dt.astimezone(UTC), datetime.now(UTC))  # a wrong future date would pin the feed
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
