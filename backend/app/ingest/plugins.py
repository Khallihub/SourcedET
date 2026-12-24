"""Source types. Each one turns a source row into news items.

To support a new kind of source, write a class with `label`, `clean_url` and `fetch`, and add it
to PLUGINS. The database, the worker and the admin panel pick it up from there.
"""

import re
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from app.ingest import fetch
from app.ingest.filters import skip_reason
from app.ingest.normalize import (
    RawItem,
    clean_text,
    detect_lang,
    image_link,
    make_excerpt,
    to_utc_iso,
)
from app.ingest.rss import parse_feed
from app.ingest.telegram import parse_channel_html


class SourcePlugin(Protocol):
    label: str

    def clean_url(self, url: str) -> str:
        """Tidy what the admin typed, or raise ValueError with a helpful message."""

    def fetch(self, src: dict, client: httpx.Client, known: set[str]) -> list[RawItem]:
        """Read the source. `known` holds the URLs we already have."""


def _web_address(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = f"https://{url}"
    if urlsplit(url).scheme not in ("http", "https") or "." not in (urlsplit(url).hostname or ""):
        raise ValueError("Enter a full web address, such as https://example.com/feed")
    return url


class Rss:
    label = "RSS feed"

    def clean_url(self, url: str) -> str:
        return _web_address(url)

    def fetch(self, src: dict, client: httpx.Client, known: set[str]) -> list[RawItem]:
        return parse_feed(src["id"], fetch.get(client, src["url"]).content, src["lang"])


class Telegram:
    label = "Telegram channel"

    def clean_url(self, url: str) -> str:
        name = re.sub(r"^(https?://)?(www\.)?t\.me/(s/)?|^@", "", url.strip()).split("/")[0]
        if not re.fullmatch(r"[A-Za-z]\w{3,31}", name, re.ASCII):
            raise ValueError("Enter a public channel name, such as addisstandardeng")
        return name

    def fetch(self, src: dict, client: httpx.Client, known: set[str]) -> list[RawItem]:
        html = fetch.get(client, f"https://t.me/s/{src['url']}").text
        if "tgme_widget_message" not in html:
            raise ValueError(f"no posts found for {src['url']} (private, renamed or empty?)")
        return parse_channel_html(src["id"], src["url"], html, src["lang"])


class WebPage:
    """A news site without a feed: follow the headline links on its listing page."""

    label = "Web page"
    MAX_NEW = 10  # article pages opened per run

    def clean_url(self, url: str) -> str:
        return _web_address(url)

    def links(self, src: dict, html: str) -> dict[str, str]:
        """{url: headline} for this site's own article links, in page order."""
        site = urlsplit(src["url"]).hostname
        out: dict[str, str] = {}
        for el in BeautifulSoup(html, "html.parser").select(src.get("link_selector") or "a[href]"):
            a = el if el.name == "a" else el.find("a", href=True)
            if a is None or not a.get("href"):
                continue
            url = urljoin(src["url"], a["href"]).split("#")[0]
            title = clean_text(el.get_text(" "))
            if urlsplit(url).hostname == site and len(title) >= 25:  # shorter links are menus
                out.setdefault(url, title)
        return out

    def fetch(self, src: dict, client: httpx.Client, known: set[str]) -> list[RawItem]:
        links = self.links(src, fetch.get(client, src["url"]).text)
        if not links:
            raise ValueError("no headline links found; check the link selector")
        items = []
        for url, title in [(u, t) for u, t in links.items() if u not in known][: self.MAX_NEW]:
            try:
                page = BeautifulSoup(fetch.get(client, url).text, "html.parser")
            except (httpx.HTTPError, ValueError):
                continue  # one broken article must not lose the others

            def meta(name: str, page: BeautifulSoup = page) -> str:
                tag = page.find("meta", attrs={"property": name}) or page.find(
                    "meta", attrs={"name": name}
                )
                return (tag.get("content") or "") if tag else ""

            excerpt = make_excerpt(meta("og:description") or meta("description"))
            if skip_reason(title, f"{title} {excerpt}"):
                continue
            items.append(
                RawItem(
                    source_id=src["id"],
                    url=url,
                    title=title,
                    excerpt=excerpt,
                    published_at=to_utc_iso(meta("article:published_time")),
                    lang=detect_lang(f"{title} {excerpt}", default=src["lang"]),
                    image=image_link(meta("og:image"), url),
                )
            )
        return items


PLUGINS: dict[str, SourcePlugin] = {"rss": Rss(), "telegram": Telegram(), "webpage": WebPage()}
