"""Public Telegram channel fetcher via the web preview at https://t.me/s/<channel>.

The preview is public (no login), which keeps us inside the brief's "public data only" rule.
"""

import httpx
from bs4 import BeautifulSoup

from app.ingest.normalize import RawItem, clean_text, detect_lang, make_excerpt, to_utc_iso
from app.ingest.rss import USER_AGENT

TITLE_MAX = 140


def _title_from_text(text: str) -> str:
    """Telegram posts have no headline: use the first line / sentence."""
    first = text.split("\n", 1)[0].strip()
    for stop in ("። ", ". ", "! ", "? "):
        if stop in first:
            first = first.split(stop, 1)[0] + stop.strip()
            break
    if len(first) > TITLE_MAX:
        first = first[:TITLE_MAX].rsplit(" ", 1)[0] + "…"
    return first


def parse_channel_html(source_id: str, channel: str, html: str, lang: str) -> list[RawItem]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[RawItem] = []
    for msg in soup.select("div.tgme_widget_message"):
        post = msg.get("data-post")  # "channel/1234"
        text_el = msg.select_one("div.tgme_widget_message_text")
        time_el = msg.select_one("a.tgme_widget_message_date time")
        if not post or not text_el:
            continue  # photo-only / service posts
        raw_text = text_el.get_text("\n", strip=True)
        text = clean_text(raw_text)
        if len(text) < 20:
            continue
        title = clean_text(_title_from_text(raw_text))
        items.append(
            RawItem(
                source_id=source_id,
                url=f"https://t.me/{post}",
                title=title,
                excerpt=make_excerpt(text),
                published_at=to_utc_iso(time_el.get("datetime") if time_el else None),
                lang=detect_lang(text, default=lang),
            )
        )
    return items


def fetch_telegram(source_id: str, channel: str, lang: str, client: httpx.Client) -> list[RawItem]:
    resp = client.get(
        f"https://t.me/s/{channel}",
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
    )
    resp.raise_for_status()
    items = parse_channel_html(source_id, channel, resp.text, lang)
    if not items:
        raise ValueError(f"no posts found for t.me/s/{channel} (private, renamed or empty?)")
    return items
