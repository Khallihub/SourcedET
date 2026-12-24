"""The one way we download pages. Source addresses are typed in by admins, so a typo or a
stolen admin secret must not let this server read its own private network."""

import ipaddress
import logging
import socket
import threading
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

USER_AGENT = "ZenaNewsBot/0.1 (+hackathon prototype; headline+link only)"
MAX_BYTES = 5_000_000
MAX_REDIRECTS = 5
MAX_SECONDS = 45  # for one page, retries included: a site that drips bytes must not hold a worker
RETRY_SECONDS = (2, 6)
ROBOTS_HOURS = 12

log = logging.getLogger("zena.ingest")
_robots: dict[str, tuple[float, RobotFileParser]] = {}
_robots_lock = threading.Lock()


class BlockedAddress(ValueError):
    pass


def check_public(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise BlockedAddress("only http and https addresses are allowed")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        found = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"cannot find {parts.hostname}") from exc
    for *_, address in found:
        if not ipaddress.ip_address(address[0]).is_global:
            raise BlockedAddress(f"{parts.hostname} is not a public address")


def _get_once(client: httpx.Client, url: str, deadline: float, robots: bool) -> httpx.Response:
    """GET with the address checked again after every redirect, and limits on size and time."""
    for _ in range(MAX_REDIRECTS + 1):
        check_public(url)
        if robots:
            check_robots(client, url, deadline)
        with client.stream("GET", url, headers={"User-Agent": USER_AGENT}) as resp:
            if resp.has_redirect_location:
                url = urljoin(url, resp.headers["location"])
                continue
            resp.raise_for_status()
            body = b""
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ValueError("page is larger than 5 MB")
                if time.monotonic() > deadline:
                    raise ValueError("the page took too long")
            headers = {"content-type": resp.headers.get("content-type", "")}
            return httpx.Response(200, headers=headers, content=body, request=resp.request)
    raise ValueError("too many redirects")


def check_robots(client: httpx.Client, url: str, deadline: float) -> None:
    """Stay away from pages the site asks robots not to read."""
    parts = urlsplit(url)
    site = f"{parts.scheme}://{parts.netloc}"
    with _robots_lock:
        at, rules = _robots.get(site, (0.0, None))
    if rules is None or time.monotonic() - at > ROBOTS_HOURS * 3600:
        rules = RobotFileParser()
        try:
            text = _get_once(client, f"{site}/robots.txt", deadline, robots=False).text
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code >= 500 or exc.response.status_code == 429:
                raise  # the rules exist but cannot be read now, so try again later
            text = ""  # no rules
        rules.parse(text.splitlines())
        with _robots_lock:
            _robots[site] = (time.monotonic(), rules)
    if not rules.can_fetch(USER_AGENT, url):
        raise ValueError(f"{parts.hostname} asks robots not to read this page (robots.txt)")


def _worth_retrying(exc: httpx.HTTPError) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code == 429 or exc.response.status_code >= 500
    return isinstance(exc, httpx.TransportError)


def get(client: httpx.Client, url: str, once_within: int | None = None) -> httpx.Response:
    """Download one page. A passing problem gets two more tries within MAX_SECONDS.
    With once_within there is one try, for pages we can do without."""
    deadline = time.monotonic() + (once_within or MAX_SECONDS)
    for pause in (None,) if once_within else (*RETRY_SECONDS, None):
        try:
            return _get_once(client, url, deadline, robots=True)
        except httpx.HTTPError as exc:
            if pause is None or not _worth_retrying(exc):
                raise
            if isinstance(exc, httpx.HTTPStatusError):
                wanted = exc.response.headers.get("retry-after", "")
                pause = max(pause, int(wanted) if wanted.isdecimal() else 0)
            if time.monotonic() + pause >= deadline:
                raise
            host = urlsplit(url).hostname
            log.info("trying %s again in %s s: %s", host, pause, type(exc).__name__)
            time.sleep(pause)
    raise AssertionError("unreachable")
