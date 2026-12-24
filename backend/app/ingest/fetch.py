"""The one way we download pages. Source addresses are typed in by admins, so a typo or a
stolen admin secret must not let this server read its own private network."""

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

USER_AGENT = "ZenaNewsBot/0.1 (+hackathon prototype; headline+link only)"
MAX_BYTES = 5_000_000
MAX_REDIRECTS = 5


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


def get(client: httpx.Client, url: str) -> httpx.Response:
    """GET with the address checked again after every redirect, and a size limit."""
    for _ in range(MAX_REDIRECTS + 1):
        check_public(url)
        with client.stream("GET", url, headers={"User-Agent": USER_AGENT}) as resp:
            if resp.is_redirect:
                url = urljoin(url, resp.headers["location"])
                continue
            resp.raise_for_status()
            body = b""
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ValueError("page is larger than 5 MB")
            headers = {"content-type": resp.headers.get("content-type", "")}
            return httpx.Response(200, headers=headers, content=body, request=resp.request)
    raise ValueError("too many redirects")
