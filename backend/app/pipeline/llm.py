"""The only module that talks to the LLM. Owned by Role 2.

Contract: call_json() returns a dict that matches the schema, or None when the answer is
unusable (declined, cut off, invalid). It raises AIUnavailable when no answer came at all,
so callers can try again later. Either way the app falls back to the original headline.
Every call is logged to llm_calls for the cost model and the AI-use log.
"""

import json
import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import nullcontext
from functools import lru_cache

import httpx
from google import genai
from google.genai import errors, types

from app import runtime
from app.config import get_settings
from app.db import session

log = logging.getLogger("zena.llm")


class AIUnavailable(Exception):
    """No answer: switched off, no credentials, network, rate limit or server error."""


_making_client = threading.Lock()


def _client() -> genai.Client:
    # lru_cache alone lets threads that start together each make one. The spare ones close
    # themselves while still in use.
    with _making_client:
        return _new_client()


@lru_cache
def _new_client() -> genai.Client:
    return genai.Client(
        api_key=get_settings().gemini_api_key,
        http_options=types.HttpOptions(
            timeout=25_000,  # milliseconds
            retry_options=types.HttpRetryOptions(attempts=2),
        ),
    )


# $ per million tokens (input, output). An unknown model is counted at the highest rate here.
PRICES = {
    "gemini-3.8-flash": (1.50, 7.50),  # the price from 1 January 2027; half that until then
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-4-carbon": (4, 20),
}
DEAREST = max(PRICES.values())

# Too weak for a purpose, measured in docs/ai-log.md. A wrong join stays until a person splits it,
# while a question without an answer is asked again later.
NOT_FOR = {"same_story": {"gemini-3.1-flash-lite"}}

BUSY_SECONDS = 120  # after a busy answer, go straight to the backup model for this long
USED_UP_SECONDS = 600  # a used-up day is tried again this often, so new credit is noticed soon
_busy_until: dict[str, float] = {}
_recent: dict[str, deque] = defaultdict(deque)  # when each model was last called
_turn = threading.Lock()


def _take_turn(model: str, wait: bool) -> None:
    """Keep background work under the provider's rate limit. Readers' questions never wait."""
    limit = get_settings().llm_calls_per_minute
    with _turn if wait else nullcontext():
        calls = _recent[model]
        while wait and limit:
            while calls and calls[0] < time.monotonic() - 60:
                calls.popleft()
            if len(calls) < limit:
                break
            time.sleep(max(0.1, calls[0] + 60 - time.monotonic()))
        calls.append(time.monotonic())


def spent_today_usd() -> float:
    """Estimated from logged tokens, since midnight in Addis Ababa."""
    with session() as conn:
        rows = conn.execute(
            """SELECT model, coalesce(sum(input_tokens), 0) AS i,
                      coalesce(sum(output_tokens), 0) AS o
               FROM llm_calls WHERE created_at >=
                   date_trunc('day', now() AT TIME ZONE 'Africa/Addis_Ababa')
                   AT TIME ZONE 'Africa/Addis_Ababa'
               GROUP BY model"""
        ).fetchall()
    total = 0.0
    for r in rows:
        price_in, price_out = PRICES.get(r["model"], DEAREST)
        total += (int(r["i"]) * price_in + int(r["o"]) * price_out) / 1_000_000
    return total


def ai_off_reason() -> str | None:
    if not get_settings().llm_enabled:
        return "LLM_ENABLED is false on the server"
    if not get_settings().gemini_api_key:
        return "GEMINI_API_KEY is not set on the server"
    settings = runtime.load()
    if not settings.ai_enabled:
        return "switched off in the admin panel"
    if spent_today_usd() >= settings.daily_ai_budget_usd:
        return "today's AI budget is used up"
    return None


def _log_call(purpose: str, model: str, usage, latency_ms: int, outcome: str) -> None:
    try:
        with session() as conn:
            conn.execute(
                """INSERT INTO llm_calls
                   (purpose, model, input_tokens, output_tokens, latency_ms, outcome)
                   VALUES (%s,%s,%s,%s,%s,%s)""",
                (
                    purpose,
                    model,
                    usage and usage.prompt_token_count,
                    # Thinking is billed as output.
                    usage
                    and (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0),
                    latency_ms,
                    outcome,
                ),
            )
    except Exception:  # noqa: BLE001 — logging must never break the pipeline
        log.exception("failed to log llm call")


def call_json(
    purpose: str,
    system: str,
    user: str,
    schema: dict,
    max_tokens: int = 8000,
    wait: bool = True,
) -> dict | None:
    """`wait=False` is for a reader who is waiting for the answer."""
    if reason := ai_off_reason():
        raise AIUnavailable(reason)
    s = get_settings()
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_json_schema=schema,
        max_output_tokens=max_tokens,  # thinking counts towards this too
        thinking_config=types.ThinkingConfig(thinking_level=s.llm_effort.upper()),
    )
    models = _background_models(purpose)
    if not wait and s.llm_reader_model:
        models = list(dict.fromkeys([*models, s.llm_reader_model]))
    models = [m for m in models if time.monotonic() >= _busy_until.get(m, 0)]
    if not models:
        raise AIUnavailable("every model is busy or used up for now")
    for model in models:
        _take_turn(model, wait)
        started = time.monotonic()
        try:
            response = _client().models.generate_content(model=model, contents=user, config=config)
            break
        except Exception as exc:  # the SDK has already retried what is worth retrying
            log.warning("%s: no answer from %s (%s: %s)", purpose, model, type(exc).__name__, exc)
            _log_call(purpose, model, None, _ms(started), "error")
            if _used_up(exc):
                _busy_until[model] = time.monotonic() + USED_UP_SECONDS
            elif _busy(exc) and model != models[-1]:
                _busy_until[model] = time.monotonic() + BUSY_SECONDS
            if model == models[-1] or not _busy(exc):
                raise AIUnavailable(str(exc)) from exc

    data, outcome = _read(response)
    if outcome != "ok":
        log.warning("%s: unusable answer (%s)", purpose, outcome)
    _log_call(purpose, model, response.usage_metadata, _ms(started), outcome)
    return data


def _used_up(exc: Exception) -> bool:
    """The provider's limit for the whole day, not only for this minute."""
    return isinstance(exc, errors.APIError) and exc.code == 429 and "PerDay" in str(exc)


def _background_models(purpose: str = "") -> list[str]:
    s = get_settings()
    models = [m.strip() for m in f"{s.llm_model},{s.llm_backup_model}".split(",")]
    return [m for m in dict.fromkeys(models) if m and m not in NOT_FOR.get(purpose, ())]


def out_of_models(purpose: str = "") -> bool:
    """True while background work has no model left, so waiting a minute would not help."""
    return all(time.monotonic() < _busy_until.get(m, 0) for m in _background_models(purpose))


def _busy(exc: Exception) -> bool:
    """Overloaded, over its rate limit or too slow: another model may still answer."""
    if isinstance(exc, errors.APIError):
        return exc.code == 429 or exc.code >= 500
    return isinstance(exc, httpx.TransportError)


def _read(response: types.GenerateContentResponse) -> tuple[dict | None, str]:
    """Only a finished answer that is a JSON object counts. Anything else is "don't know"."""
    if not response.candidates:
        return None, "refusal"  # the question itself was blocked
    reason = response.candidates[0].finish_reason
    if reason == types.FinishReason.MAX_TOKENS:
        return None, "invalid"  # cut off
    if reason != types.FinishReason.STOP:
        return None, "refusal"  # safety, blocklist, recitation...
    try:
        data = json.loads(response.text or "")
    except json.JSONDecodeError:
        return None, "invalid"
    return (data, "ok") if isinstance(data, dict) else (None, "invalid")


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)
