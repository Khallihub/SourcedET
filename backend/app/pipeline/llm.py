"""The only module that talks to the LLM. Owned by Role 2.

Contract: call_json() returns a dict that matches the schema, or None.
None means "AI unavailable or unsure" and every caller must degrade gracefully
(show the headline instead of a summary, keep items in separate stories, etc.).
Every call is logged to llm_calls for the cost model and the AI-use log.
"""

import json
import logging
import time
from functools import lru_cache

import anthropic

from app.config import get_settings
from app.db import session

log = logging.getLogger("zena.llm")


@lru_cache
def _client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    # Zero-arg client resolves ANTHROPIC_API_KEY or an `ant auth login` profile.
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def ai_enabled() -> bool:
    return get_settings().llm_enabled


def _log_call(purpose: str, model: str, usage, latency_ms: int, outcome: str) -> None:
    try:
        with session() as conn:
            conn.execute(
                """INSERT INTO llm_calls
                   (purpose, model, input_tokens, output_tokens, latency_ms, outcome)
                   VALUES (?,?,?,?,?,?)""",
                (
                    purpose,
                    model,
                    getattr(usage, "input_tokens", None),
                    getattr(usage, "output_tokens", None),
                    latency_ms,
                    outcome,
                ),
            )
    except Exception:  # noqa: BLE001 — logging must never break the pipeline
        log.exception("failed to log llm call")


def call_json(
    purpose: str, system: str, user: str, schema: dict, max_tokens: int = 4000
) -> dict | None:
    if not ai_enabled():
        return None
    s = get_settings()
    started = time.monotonic()
    try:
        response = _client().beta.messages.create(
            model=s.llm_model,
            max_tokens=max_tokens,
            # On a policy decline the API retries on a fallback model inside the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={
                "effort": s.llm_effort,
                "format": {"type": "json_schema", "schema": schema},
            },
            system=system,
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.RateLimitError:
        log.warning("%s: rate limited after retries", purpose)
        _log_call(purpose, s.llm_model, None, _ms(started), "error")
        return None
    except anthropic.APIStatusError as exc:
        log.warning("%s: API error %s %s", purpose, exc.status_code, exc.message)
        _log_call(purpose, s.llm_model, None, _ms(started), "error")
        return None
    except anthropic.APIConnectionError:
        log.warning("%s: network error", purpose)
        _log_call(purpose, s.llm_model, None, _ms(started), "error")
        return None
    except Exception as exc:  # noqa: BLE001 — e.g. no credentials configured
        log.warning("%s: LLM unavailable: %s", purpose, exc)
        _log_call(purpose, s.llm_model, None, _ms(started), "error")
        return None

    latency = _ms(started)
    if response.stop_reason != "end_turn":
        # refusal, max_tokens, schema_enforcement_failed... -> treat as "don't know"
        outcome = "refusal" if response.stop_reason == "refusal" else "invalid"
        log.warning("%s: unusable stop_reason=%s", purpose, response.stop_reason)
        _log_call(purpose, response.model, response.usage, latency, outcome)
        return None

    text = next((b.text for b in reversed(response.content) if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        _log_call(purpose, response.model, response.usage, latency, "invalid")
        return None
    _log_call(purpose, response.model, response.usage, latency, "ok")
    return data


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)
