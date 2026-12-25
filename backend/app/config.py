"""Central settings, read from environment / .env. Never hardcode secrets."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Payments for Premium (app/payments.py). Empty key = off.
    chapa_secret_key: str = ""
    chapa_live: bool = False  # a live key takes real money only with this on

    # Storage
    database_url: str = "postgresql://zena:zena@localhost:5433/zena"

    # Telegram
    telegram_bot_token: str = ""
    miniapp_url: str = "https://example.vercel.app"  # public HTTPS URL of the Mini App

    # AI (Role 2 owns these). Empty key => AI disabled, app degrades to headlines only.
    gemini_api_key: str = ""
    llm_model: str = "gemini-3.8-flash"
    # Comma-separated, tried in this order when the first is busy or used up for the day.
    llm_backup_model: str = "gemini-3.5-flash-lite,gemini-3.1-flash-lite"
    llm_reader_model: str = "gemini-3.5-flash"  # last resort for readers' questions only
    llm_calls_per_minute: int = 12  # background work; Gemini's free tier allows 15. 0 = no limit
    llm_effort: Literal["low", "medium", "high"] = "low"  # how long the model thinks
    llm_enabled: bool = True

    # Embeddings: "onnx" (multilingual model in embed_model_dir) or "hash" (baseline, tests)
    embedder: str = "onnx"
    embed_model_dir: str = "~/.cache/zena-models/e5-small"

    # Pipeline knobs (tune with evals/eval_cluster.py; they depend on the embedding model).
    # These are first defaults: the admin panel overrides them (app/runtime.py).
    cluster_window_hours: int = 48
    sim_auto_merge: float = 0.80  # >= this: same story, no LLM call. 0.70 joined a wrong one
    sim_ask_llm: float = 0.22  # between the two: the LLM judge decides

    # Worker
    run_worker: bool = False  # true = also run app/worker.py's loop inside the API process

    # API
    cors_origins: str = "http://localhost:3001"  # comma-separated
    admin_secret: str = ""  # at least 16 characters, or the admin panel stays off
    allow_dev_auth: bool = False  # LOCAL ONLY: requests without Telegram data act as a test user


@lru_cache
def get_settings() -> Settings:
    return Settings()
