import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from app.api.telegram_auth import InvalidInitData, validate_init_data

BOT_TOKEN = "123456:TEST-TOKEN"


def make_init_data(user: dict, token: str = BOT_TOKEN, auth_date: int | None = None) -> str:
    fields = {"auth_date": str(auth_date or int(time.time())), "user": json.dumps(user)}
    dcs = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def test_valid_init_data():
    out = validate_init_data(make_init_data({"id": 42, "first_name": "Abebe"}), BOT_TOKEN)
    assert out["user"]["id"] == 42


def test_tampered_init_data_rejected():
    data = make_init_data({"id": 42}).replace("42", "43")
    with pytest.raises(InvalidInitData):
        validate_init_data(data, BOT_TOKEN)


def test_expired_init_data_rejected():
    with pytest.raises(InvalidInitData):
        validate_init_data(make_init_data({"id": 1}, auth_date=1), BOT_TOKEN)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("RUN_WORKER", "false")
    monkeypatch.setenv("LLM_ENABLED", "false")
    from app.config import get_settings

    get_settings.cache_clear()
    from app.api.main import app
    from app.db import session

    with TestClient(app) as c:
        with session() as conn:
            conn.execute("INSERT INTO sources (id,name,type,url,lang) "
                         "VALUES ('s1','Src One','rss','x','en')")
            conn.execute("INSERT INTO items (source_id,url,title,lang,published_at) "
                         "VALUES ('s1','https://a/1','Bank raises rates','en','2026-12-24T05:00:00Z')")
        yield c
    get_settings.cache_clear()


def test_health_and_pipeline_without_ai(client):
    from app.pipeline.cluster import run_clustering
    from app.pipeline.summarize import run_summaries

    assert client.get("/health").json()["items"] == 1
    assert run_clustering()["seed"] == 1
    assert run_summaries()["fallback"] == 1  # AI off -> graceful fallback, no crash

    feed = client.get("/stories").json()["stories"]
    assert feed[0]["headline"] == "Bank raises rates"
    assert feed[0]["summary_status"] == "fallback"
    detail = client.get(f"/stories/{feed[0]['id']}").json()
    assert detail["items"][0]["url"] == "https://a/1"
