"""The only module that talks to the LLM. Owned by Role 2.

Contract: call_json() returns a dict that matches the schema, or None when the answer is
unusable (declined, cut off, invalid). It raises AIUnavailable when no answer came at all,
so callers can try again later. Either way the app falls back to the original headline.
Every call is logged to llm_calls for the cost model and the AI-use log.
"""

import json
import logging
import time
from functools import lru_cache

import anthropic

from app import runtime
from app.config import get_settings
from app.db import session

log = logging.getLogger("zena.llm")


class AIUnavailable(Exception):
    """No answer: switched off, no credentials, network, rate limit or server error."""


@lru_cache
def _client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    # Zero-arg client resolves ANTHROPIC_API_KEY or an `ant auth login` profile.
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


# $ per million tokens (input, output). An unknown model is counted at the highest rate here.
PRICES = {
    "claude-opus-5-6": (4, 20),
    "claude-sonnet-5-6": (2, 10),
    "claude-haiku-5-5": (0.10, 0.50),
}
DEAREST = max(PRICES.values())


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
    if reason := ai_off_reason():
        raise AIUnavailable(reason)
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
    except Exception as exc:  # the SDK has already retried what is worth retrying
        log.warning("%s: no answer (%s: %s)", purpose, type(exc).__name__, exc)
        _log_call(purpose, s.llm_model, None, _ms(started), "error")
        raise AIUnavailable(str(exc)) from exc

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
