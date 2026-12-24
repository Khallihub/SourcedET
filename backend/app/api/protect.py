"""Around every request: a request id, a limit per address, and one shape for every error.

Errors are always {"detail": ..., "request_id": ...}. The id is also in the X-Request-ID header
and in each log line, so a reader's screenshot leads to the right place in the logs.
Counts live in memory: the API runs as one process.
"""

import logging
import threading
import time
import uuid
from collections import deque
from contextvars import ContextVar

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

log = logging.getLogger("zena.api")
request_id: ContextVar[str] = ContextVar("request_id", default="-")


class Limit:
    """At most `count` hits per key within `seconds`."""

    MAX_KEYS = 20_000

    def __init__(self, count: int, seconds: int):
        self.count, self.seconds = count, seconds
        self.hits: dict[str, deque[float]] = {}
        self.lock = threading.Lock()

    def _recent(self, key: str) -> deque[float]:
        hits = self.hits.get(key, deque())
        while hits and hits[0] <= time.monotonic() - self.seconds:
            hits.popleft()
        return hits

    def full(self, key: str) -> bool:
        with self.lock:
            return len(self._recent(key)) >= self.count

    def add(self, key: str) -> None:
        with self.lock:
            if len(self.hits) >= self.MAX_KEYS:  # many addresses at once must not fill the memory
                self.hits = {k: v for k in list(self.hits) if (v := self._recent(k))}
                if len(self.hits) >= self.MAX_KEYS:
                    self.hits.clear()
            hits = self._recent(key)
            hits.append(time.monotonic())
            self.hits[key] = hits


# Generous: many phones in Ethiopia reach us through one shared address.
requests = Limit(600, 60)
wrong_secrets = Limit(20, 600)


def _address(request: Request) -> str:
    """Caddy writes the caller's address last in X-Forwarded-For; earlier ones can be made up."""
    forwarded = request.headers.get("x-forwarded-for", "").rsplit(",", 1)[-1].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def _error(status: int, detail, headers: dict | None = None) -> JSONResponse:
    body = {"detail": detail, "request_id": request_id.get()}
    return JSONResponse(jsonable_encoder(body), status, headers)


async def _guard(request: Request, call_next):
    rid = uuid.uuid4().hex[:12]
    request_id.set(rid)
    who = _address(request)
    is_admin = request.url.path.startswith("/api/v1/admin")
    limit = next(
        (x for x in (requests, *([wrong_secrets] if is_admin else [])) if x.full(who)), None
    )
    if limit:
        response = _error(429, "Too many requests. Please wait a little.",
                          {"Retry-After": str(limit.seconds)})
    else:
        requests.add(who)
        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001 - the reader gets an id, the details stay in our log
            log.exception("%s %s failed", request.method, request.url.path)
            response = _error(500, "Something went wrong on our side.")
        if is_admin and response.status_code == 403:
            wrong_secrets.add(who)
    response.headers["X-Request-ID"] = rid
    return response


def install(app: FastAPI) -> None:
    app.middleware("http")(_guard)

    @app.exception_handler(HTTPException)
    async def refused(_request: Request, exc: HTTPException):
        return _error(exc.status_code, exc.detail, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(_request: Request, exc: RequestValidationError):
        # What the caller sent is not repeated back: it may be private.
        problems = [{k: e[k] for k in ("loc", "msg", "type")} for e in exc.errors()]
        return _error(422, problems)


def log_request_ids() -> None:
    make = logging.getLogRecordFactory()

    def with_id(*args, **kwargs):
        record = make(*args, **kwargs)
        record.request_id = request_id.get()
        return record

    logging.setLogRecordFactory(with_id)
