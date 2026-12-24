"""Public Telegram channel fetcher via the web preview at https://t.me/s/<channel>.

The preview is public (no login), which keeps us inside the brief's "public data only" rule.
"""

import re

import httpx
from bs4 import BeautifulSoup

from app.ingest.filters import skip_reason
from app.ingest.normalize import RawItem, clean_text, detect_lang, make_excerpt, to_utc_iso
from app.ingest.rss import USER_AGENT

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


def _post_text(text_el) -> str:
    # Only <br> is a line break. Splitting at every tag cut headlines at bold words and hashtags.
    for br in text_el.find_all("br"):
        br.replace_with("\n")
    return text_el.get_text("").strip()


def parse_channel_html(source_id: str, channel: str, html: str, lang: str) -> list[RawItem]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[RawItem] = []
    for msg in soup.select("div.tgme_widget_message"):
        post = msg.get("data-post")  # "channel/1234"
        text_el = msg.select_one("div.tgme_widget_message_text")
        time_el = msg.select_one("a.tgme_widget_message_date time")
        if not post or not text_el:
            continue  # photo-only / service posts
        raw = _post_text(text_el)
        full = clean_text(raw)
        title = _title_from_text(raw)
        text = _plain(raw)
        if not title or len(text) < MIN_TEXT or skip_reason(title, full):
            continue
        # Do not repeat the headline in the excerpt.
        body = text.removeprefix(title.removesuffix("…")).strip()
        items.append(
            RawItem(
                source_id=source_id,
                url=f"https://t.me/{post}",
                title=title,
                excerpt=make_excerpt(body),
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
    if "tgme_widget_message" not in resp.text:
        raise ValueError(f"no posts found for t.me/s/{channel} (private, renamed or empty?)")
    return parse_channel_html(source_id, channel, resp.text, lang)
