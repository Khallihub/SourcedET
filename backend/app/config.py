"""Central settings, read from environment / .env. Never hardcode secrets."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # Storage
    database_url: str = "postgresql://zena:zena@localhost:5433/zena"

    # Telegram
    telegram_bot_token: str = ""
    miniapp_url: str = "https://example.vercel.app"  # public HTTPS URL of the Mini App

    # AI (Role 2 owns these). Empty key => AI disabled, app degrades to headlines only.
    anthropic_api_key: str = ""
    llm_model: str = "claude-opus-5-6"
    llm_effort: str = "low"  # low | medium | high — tune per route with evals
    llm_enabled: bool = True

    # Embeddings: "onnx" (multilingual model in embed_model_dir) or "hash" (baseline, tests)
    embedder: str = "onnx"
    embed_model_dir: str = "~/.cache/zena-models/e5-small"

    # Pipeline knobs (tune with evals/eval_cluster.py; they depend on the embedding model)
    cluster_window_hours: int = 48
    sim_auto_merge: float = 0.70  # >= this: same story, no LLM call
    sim_ask_llm: float = 0.22  # between the two: the LLM judge decides

    # Worker
    run_worker: bool = True  # run ingest+pipeline loop inside the API process
    worker_interval_minutes: int = 10

    # API
    cors_origins: str = "http://localhost:3001"  # comma-separated
    admin_secret: str = ""  # empty = POST /admin/ingest is switched off
    require_telegram_auth: bool = False  # flip to True once the Mini App sends initData


@lru_cache
def get_settings() -> Settings:
    return Settings()
