"""The daily digest: the day's main stories, sent by the bot to Plus readers at the hour they chose.

The worker calls send_due() on every tick. A reader is marked before the message goes out, so a
crash can cost one digest but never sends two.
"""

import logging
import time
from html import escape

import httpx

from app.config import get_settings
from app.db import session
from app.users import PLAN

log = logging.getLogger("zena.digest")
STORIES = 5
BATCH = 100  # per tick, so news collection is never held up for long
TEXT = {
    "en": ("Your news today", "Open ZenaPulse", "sources"),
    "am": ("የዛሬ ዜናዎችዎ", "ZenaPulseን ክፈት", "ምንጮች"),
}


def _claim() -> list[dict]:
    """Readers whose hour has come today. Three hours late is still useful, later is not."""
    with session() as conn:
        conn.execute("DELETE FROM ask_log WHERE created_at < now() - interval '2 days'")
        return conn.execute(
            f"""WITH clock AS (SELECT now() AT TIME ZONE 'Africa/Addis_Ababa' AS at)
                UPDATE users SET digest_sent_on = (SELECT at::date FROM clock)
                WHERE telegram_user_id IN (
                    SELECT telegram_user_id FROM users, clock
                    WHERE digest AND NOT blocked AND {PLAN}='plus'
                      AND digest_sent_on IS DISTINCT FROM at::date
                      AND extract(hour FROM at) BETWEEN digest_hour AND digest_hour + 2
                    LIMIT {BATCH} FOR UPDATE OF users SKIP LOCKED)
                RETURNING telegram_user_id AS id, language, topics"""
        ).fetchall()


def _stories(topics: list[str]) -> list[dict]:
    """The stories most outlets carried in the last day, in the reader's topics if any."""
    with session() as conn:
        return conn.execute(
            """SELECT st.headline, st.title_en, st.title_am, count(DISTINCT s.publisher) AS outlets,
                      (array_agg(i.url ORDER BY i.published_at))[1] AS url,
                      (array_agg(s.publisher ORDER BY i.published_at))[1] AS publisher
               FROM stories st JOIN story_items si ON si.story_id=st.id
               JOIN items i ON i.id=si.item_id JOIN sources s ON s.id=i.source_id
               WHERE st.is_news AND NOT st.hidden AND st.updated_at > now() - interval '1 day'
                 AND (%(topics)s::text[] = '{}' OR st.topic = ANY(%(topics)s))
               GROUP BY st.id ORDER BY outlets DESC, st.updated_at DESC LIMIT %(limit)s""",
            {"topics": topics, "limit": STORIES},
        ).fetchall()


def message(lang: str, stories: list[dict]) -> str:
    title, _, sources = TEXT[lang]
    lines = [f"<b>{title}</b>"]
    for s in stories:
        name = escape(s[f"title_{lang}"] or s["headline"])
        by = escape(s["publisher"])
        if s["outlets"] > 1:
            by += f" +{s['outlets'] - 1} {sources}"
        lines.append(f'• <a href="{escape(s["url"])}">{name}</a>\n  {by}')
    return "\n\n".join(lines)


def send_due(client: httpx.Client | None = None) -> int:
    s = get_settings()
    if not s.telegram_bot_token:
        return 0
    readers = _claim()
    if not readers:
        return 0
    sent = 0
    with client or httpx.Client(timeout=15) as http:
        for reader in readers:
            stories = _stories(reader["topics"])
            if not stories:
                continue
            button = {"text": TEXT[reader["language"]][1], "web_app": {"url": s.miniapp_url}}
            try:
                out = http.post(
                    f"https://api.telegram.org/bot{s.telegram_bot_token}/sendMessage",
                    json={
                        "chat_id": reader["id"],
                        "text": message(reader["language"], stories),
                        "parse_mode": "HTML",
                        "link_preview_options": {"is_disabled": True},
                        "reply_markup": {"inline_keyboard": [[button]]},
                    },
                )
            except httpx.HTTPError as exc:
                log.warning("digest not sent: %s", type(exc).__name__)  # its text holds the token
                continue
            sent += out.is_success
            if out.status_code == 403:  # the reader stopped the bot
                with session() as conn:
                    conn.execute(
                        "UPDATE users SET digest=false WHERE telegram_user_id=%s", (reader["id"],)
                    )
            elif not out.is_success:
                log.warning("digest refused: %s", out.status_code)
            time.sleep(0.05)  # Telegram allows about 30 messages a second
    log.info("digest: %d of %d sent", sent, len(readers))
    return sent
