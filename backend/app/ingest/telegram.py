"""Read Telegram channels using a Telethon user client session (as in post_summarizer).

Supports both public channel usernames and numeric private channel IDs that the signed-in
account belongs to.
"""

import asyncio
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from telethon import TelegramClient
from telethon.sessions import StringSession

from app.config import get_settings
from app.ingest.filters import skip_reason
from app.ingest.normalize import (
    RawItem,
    clean_text,
    detect_lang,
    make_excerpt,
    to_utc_iso,
)

TITLE_MAX = 140
MIN_TEXT = 25
MIN_SENTENCE = 25  # shorter "sentences" are abbreviations: "AUCTION NO.", "G. R."

URL = re.compile(r"https?://\S+|\bt\.me/\S+")
# "#Daily_Brief :", "News:", "#Video_News :-" and similar labels before the real headline.
LABEL = re.compile(
    r"^\W*(news|news[ _]alert|daily[ _]brief|video[ _]news|opinion|op[ _]ed|update|breaking|"
    r"analysis|feature|interview)\s*:-?\s*",
    re.IGNORECASE,
)
HASHTAG = re.compile(r"#(\w+)")
# A full stop ends a sentence after a real word, "31.9pc", "40%" or a year, not after "NO." or "G.".
SENTENCE_END = re.compile(
    r"(?<=[።!?])\s+|"
    r"(?:(?<=[^\W\d_]{3}\.)|(?<=\dpc\.)|(?<=[\d%]\.))\s+(?=\W?[A-Z\u1200-\u137F])"
)
NUMERIC_ID = re.compile(r"^-?\d+$")

# SQLite session files and a single MTProto client must not be used concurrently across threads.
_client_lock = threading.Lock()
_local = threading.local()


def _plain(line: str) -> str:
    """One readable line: no links or labels, and '#El_Niño' becomes 'El Niño'."""
    line = LABEL.sub("", clean_text(URL.sub(" ", line)))
    line = HASHTAG.sub(lambda m: m.group(1).replace("_", " "), line)
    return re.sub(r"\s+([,.:;’'!?])", r"\1", line).strip()


def _title_from_text(raw: str) -> str:
    """Telegram posts have no headline: use the first real line, cut at the first sentence."""
    for line in raw.split("\n"):
        if not re.sub(r"#\w+|\W", "", URL.sub("", line)):
            continue  # only hashtags, emoji or links
        title = _plain(line)
        if len(title) < 5:
            continue
        out = ""
        for part in SENTENCE_END.split(title):
            out = f"{out} {part}".strip()
            if len(out) >= MIN_SENTENCE:
                break
        if len(out) > TITLE_MAX:
            out = out[:TITLE_MAX].rsplit(" ", 1)[0] + "…"
        return out
    return ""


def _parse_channel_ref(channel: str) -> int | str:
    value = channel.strip()
    if NUMERIC_ID.fullmatch(value):
        return int(value)
    return value


def _message_url(entity: Any, channel: str, msg_id: int) -> str:
    username = getattr(entity, "username", None)
    if username:
        return f"https://t.me/{username}/{msg_id}"
    ref = _parse_channel_ref(channel)
    if isinstance(ref, str):
        return f"https://t.me/{ref.lstrip('@')}/{msg_id}"
    entity_id = getattr(entity, "id", None)
    if isinstance(entity_id, int):
        return f"https://t.me/c/{entity_id}/{msg_id}"
    raw_id = str(abs(ref))
    if raw_id.startswith("100") and len(raw_id) > 10:
        raw_id = raw_id[3:]
    return f"https://t.me/c/{raw_id}/{msg_id}"


def message_to_item(
    source_id: str,
    url: str,
    raw_text: str | None,
    published_at: str | datetime | None,
    lang: str,
) -> RawItem | None:
    """Convert one Telegram message into a RawItem, or None if empty or filtered."""
    raw = (raw_text or "").strip()
    if not raw:
        return None
    full = clean_text(raw)
    title = _title_from_text(raw)
    text = _plain(raw)
    if not title or len(text) < MIN_TEXT or skip_reason(title, full):
        return None
    body = text.removeprefix(title.removesuffix("…")).strip()
    return RawItem(
        source_id=source_id,
        url=url,
        title=title,
        excerpt=make_excerpt(body),
        published_at=to_utc_iso(published_at),
        lang=detect_lang(text, default=lang),
        image=None,
    )


def _build_client() -> TelegramClient:
    settings = get_settings()
    if not settings.telegram_api_id or not settings.telegram_api_hash:
        raise RuntimeError(
            "TELEGRAM_API_ID and TELEGRAM_API_HASH must be set to fetch Telegram channels."
        )
    if settings.telegram_session_string:
        session: Any = StringSession(settings.telegram_session_string)
    else:
        session = settings.telegram_session_name
    return TelegramClient(session, settings.telegram_api_id, settings.telegram_api_hash)


async def _ensure_connected(client: TelegramClient) -> TelegramClient:
    if not client.is_connected():
        await client.connect()
    if not await client.is_user_authorized():
        raise RuntimeError(
            "Telethon user session is not authorized. Set TELEGRAM_SESSION_STRING "
            "or sign in once to create the session file."
        )
    return client


async def _resolve_entity(client: TelegramClient, channel: str) -> Any:
    ref = _parse_channel_ref(channel)
    entity = await client.get_entity(ref)
    if isinstance(entity, list):
        if not entity:
            raise ValueError(f"channel '{channel}' could not be resolved")
        entity = entity[0]
    return entity


async def _fetch_with_client(
    client: TelegramClient,
    source_id: str,
    channel: str,
    lang: str,
    limit: int,
) -> list[RawItem]:
    await _ensure_connected(client)
    entity = await _resolve_entity(client, channel)
    items: list[RawItem] = []
    async for msg in client.iter_messages(entity, limit=limit):
        item = message_to_item(
            source_id=source_id,
            url=_message_url(entity, channel, msg.id),
            raw_text=getattr(msg, "raw_text", None) or getattr(msg, "message", None),
            published_at=getattr(msg, "date", None),
            lang=lang,
        )
        if item is not None:
            items.append(item)
    return items


class _SessionHolder:
    """Lazy, thread-local Telethon client reused across multiple channel fetches."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.client: TelegramClient | None = None

    def run(self, source_id: str, channel: str, lang: str, limit: int) -> list[RawItem]:
        if self.loop is None:
            self.loop = asyncio.new_event_loop()
        if self.client is None:
            self.client = _build_client()
        return self.loop.run_until_complete(
            _fetch_with_client(self.client, source_id, channel, lang, limit)
        )

    def close(self) -> None:
        try:
            if self.client is not None and self.loop is not None and self.client.is_connected():
                self.loop.run_until_complete(self.client.disconnect())
        finally:
            if self.loop is not None:
                self.loop.close()
            self.client = None
            self.loop = None


@contextmanager
def reuse_session() -> Iterator[None]:
    """Reuse a single Telethon MTProto connection for all Telegram fetches in this thread."""
    if getattr(_local, "holder", None) is not None:
        yield
        return
    with _client_lock:
        holder = _SessionHolder()
        _local.holder = holder
        try:
            yield
        finally:
            _local.holder = None
            holder.close()


def fetch_channel_messages(
    source_id: str,
    channel: str,
    lang: str,
    limit: int | None = None,
) -> list[RawItem]:
    """Fetch recent messages from a Telegram channel via Telethon."""
    fetch_limit = limit if limit is not None else get_settings().telegram_fetch_limit
    holder: _SessionHolder | None = getattr(_local, "holder", None)
    if holder is not None:
        return holder.run(source_id, channel, lang, fetch_limit)
    with reuse_session():
        return _local.holder.run(source_id, channel, lang, fetch_limit)
