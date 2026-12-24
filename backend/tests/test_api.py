import hashlib
import hmac
import json
import time
from datetime import UTC, datetime
from urllib.parse import urlencode

import pytest

from app.api.telegram_auth import InvalidInitData, validate_init_data

BOT_TOKEN = "123456:TEST-TOKEN"
V1 = "/api/v1"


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


def test_a_sign_in_from_the_future_is_rejected():
    ahead = int(time.time()) + 3600
    with pytest.raises(InvalidInitData):
        validate_init_data(make_init_data({"id": 1}, auth_date=ahead), BOT_TOKEN)


def test_feed_works_without_ai(client, add_item, stories):
    from app.pipeline.summarize import run_summaries

    add_item("Fortune", "Bank raises rates")
    assert client.get("/health").json()["items"] == 1
    assert stories()["seed"] == 1
    run_summaries()  # AI is off: no crash

    story = client.get(f"{V1}/feed").json()["stories"][0]
    assert story["headline"] == "Bank raises rates"
    assert story["summary_status"] == "pending"
    assert story["sources"] == [{"publisher": "Fortune", "url": "https://a/1"}]
    detail = client.get(f"{V1}/clusters/{story['id']}").json()
    assert detail["items"][0]["url"] == "https://a/1"
    assert client.get(f"{V1}/clusters/999").status_code == 404


def test_paging_keeps_stories_that_share_a_timestamp(client, add_item, stories):
    at = datetime.now(UTC).replace(microsecond=0).isoformat()
    for n, word in enumerate(["coffee", "airport", "football", "electricity", "tourism"]):
        add_item("Fortune", f"{word} {n}", at=at)
    stories()
    seen, cursor = [], None
    while True:
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        page = client.get(f"{V1}/feed", params=params).json()
        seen += [s["id"] for s in page["stories"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert len(seen) == len(set(seen)) == 5
    assert client.get(f"{V1}/feed", params={"cursor": "junk"}).status_code == 422


def test_feed_names_outlets_that_stopped_updating(client, db, add_item):
    add_item("Fortune", "Bank raises rates")
    with db() as conn:
        conn.execute("UPDATE sources SET status='error' WHERE id='fortune'")
    assert client.get(f"{V1}/feed").json()["stale_publishers"] == ["Fortune"]


# ---------------------------------------------------------------- Telegram users
@pytest.mark.parametrize("headers", [{}, {"X-Telegram-Init-Data": "user=%7B%7D&hash=x"}])
def test_missing_or_forged_users_are_refused(client, headers):
    assert client.post(f"{V1}/auth/telegram", headers=headers).status_code == 401
    assert client.get(f"{V1}/preferences", headers=headers).status_code == 401
    ask = client.post(f"{V1}/ask", headers=headers, json={"question": "What happened?"})
    assert ask.status_code == 401


def test_dev_user_works_only_when_switched_on(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "allow_dev_auth", True)
    assert client.post(f"{V1}/auth/telegram").json()["user"]["first_name"] == "Dev"
    forged = {"X-Telegram-Init-Data": "user=x&hash=x"}
    assert client.post(f"{V1}/auth/telegram", headers=forged).status_code == 401


def test_each_user_has_their_own_preferences(client):
    a = {"X-Telegram-Init-Data": make_init_data({"id": 7})}
    b = {"X-Telegram-Init-Data": make_init_data({"id": 8})}
    body = {"language": "en", "topics": ["agriculture"]}
    assert client.put(f"{V1}/preferences", headers=a, json=body).status_code == 200
    assert client.post(f"{V1}/auth/telegram", headers=a).json()["preferences"] == body
    assert client.get(f"{V1}/preferences", headers=b).json()["language"] == "am"
    bad = {"language": "en", "topics": ["gossip"]}
    assert client.put(f"{V1}/preferences", headers=a, json=bad).status_code == 422
