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
def client(db):
    from app.api.main import app

    with TestClient(app) as c:
        yield c


def build_stories():
    from app.pipeline.cluster import run_clustering
    from app.pipeline.embed import embed_new_items

    embed_new_items()
    return run_clustering()


def test_feed_works_without_ai(client, add_item):
    from app.pipeline.summarize import run_summaries

    add_item("Fortune", "Bank raises rates")
    assert client.get("/health").json()["items"] == 1
    assert build_stories()["seed"] == 1
    run_summaries()  # AI is off: no crash

    story = client.get("/stories").json()["stories"][0]
    assert story["headline"] == "Bank raises rates"
    assert story["summary_status"] == "pending"
    detail = client.get(f"/stories/{story['id']}").json()
    assert detail["items"][0]["url"] == "https://a/1"
    assert client.get("/stories/999").status_code == 404


def test_paging_keeps_stories_that_share_a_timestamp(client, add_item):
    for n, word in enumerate(["coffee", "airport", "football", "electricity", "tourism"]):
        add_item("Fortune", f"{word} {n}")
    build_stories()
    seen, cursor = [], None
    while True:
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        page = client.get("/stories", params=params).json()
        seen += [s["id"] for s in page["stories"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert len(seen) == len(set(seen)) == 5
    assert client.get("/stories", params={"cursor": "junk"}).status_code == 422


def test_admin_ingest_needs_the_secret(client, monkeypatch):
    ran = []
    monkeypatch.setattr("app.api.main.run_cycle", lambda: ran.append(1))
    assert client.post("/admin/ingest").status_code == 403
    ok = client.post("/admin/ingest", headers={"X-Admin-Secret": "test-secret"})
    assert ok.status_code == 202 and ran == [1]
