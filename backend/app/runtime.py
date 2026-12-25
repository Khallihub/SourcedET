"""Settings an admin can change while the app runs. Secrets are not here on purpose, and neither
is any switch for the summary check or the privacy filter: those always stay on.

The defaults apply until something is saved. Limits live in the types, so a bad value is refused.
"""

from typing import Annotated, Self

from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.config import get_settings
from app.db import session
from app.pipeline.prompts import TOPICS

Word = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


def _env(name: str):
    return Field(default_factory=lambda: getattr(get_settings(), name))


class RuntimeSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # AI
    ai_enabled: bool = True
    daily_ai_budget_usd: float = Field(10, ge=0, le=500)
    summaries_per_cycle: int = Field(20, ge=0, le=100)
    ask_enabled: bool = True
    ask_min_similarity: float = Field(0.18, ge=0, le=1)
    ask_per_user_per_day: int = Field(20, ge=0, le=500)
    # Subscription
    plus_ask_per_day: int = Field(100, ge=0, le=1000)
    plus_price_birr: int = Field(0, ge=0, le=100_000)  # per month, 0 = not shown
    # Grouping
    sim_ask_llm: Annotated[float, Field(ge=0, le=1)] = _env("sim_ask_llm")
    sim_auto_merge: Annotated[float, Field(ge=0, le=1)] = _env("sim_auto_merge")
    cluster_window_hours: Annotated[int, Field(ge=6, le=168)] = _env("cluster_window_hours")
    # Feed
    story_max_age_days: int = Field(14, ge=1, le=90)
    source_quiet_hours: int = Field(48, ge=1, le=720)
    show_images: bool = True
    show_views: bool = True  # look for and show different views on disputed stories
    show_tone: bool = True  # positive or negative coverage, and loaded words, per report
    topics: list[str] = Field(default_factory=lambda: list(TOPICS))  # shown, in this order
    blocked_words: list[Word] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.sim_ask_llm > self.sim_auto_merge:
            raise ValueError("'Ask the AI' similarity must not be above 'join automatically'")
        if unknown := set(self.topics) - set(TOPICS):
            raise ValueError(f"unknown topics: {', '.join(sorted(unknown))}")
        self.topics = list(dict.fromkeys(self.topics))
        return self


def load() -> RuntimeSettings:
    with session() as conn:
        row = conn.execute("SELECT value FROM app_state WHERE key='settings'").fetchone()
    return RuntimeSettings(**(row["value"] if row else {}))


def save(new: RuntimeSettings) -> None:
    set_state("settings", new.model_dump())


def get_state(key: str) -> dict | None:
    with session() as conn:
        row = conn.execute("SELECT value FROM app_state WHERE key=%s", (key,)).fetchone()
    return row["value"] if row else None


def set_state(key: str, value: dict) -> None:
    with session() as conn:
        conn.execute(
            """INSERT INTO app_state (key, value) VALUES (%s, %s)
               ON CONFLICT (key) DO UPDATE SET value=excluded.value, updated_at=now()""",
            (key, Jsonb(value)),
        )
