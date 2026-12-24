import httpx
import pytest

from app import digest, users
from tests.test_api import make_init_data

V1 = "/api/v1"
ADMIN = {"X-Admin-Secret": "test-secret-long-enough"}
ABEBE = {"id": 42, "first_name": "Abebe", "username": "abebe",
         "photo_url": "https://t.me/i/userpic/320/a.svg"}


@pytest.fixture
def abebe(client):
    client.headers.update({"X-Telegram-Init-Data": make_init_data(ABEBE)})
    client.post(f"{V1}/auth/telegram")
    return client


def test_profile_comes_from_telegram_and_extras_are_optional(abebe):
    me = abebe.get(f"{V1}/me").json()
    assert (me["first_name"], me["username"], me["photo_url"]) == (
        "Abebe", "abebe", ABEBE["photo_url"])
    assert (me["city"], me["occupation"], me["plan"]) == ("", "", "free")
    assert abebe.put(f"{V1}/me", json={"city": " Adama "}).json()["city"] == "Adama"
    abebe.post(f"{V1}/auth/telegram")  # signing in again keeps the reader's own words
    assert abebe.get(f"{V1}/me").json()["city"] == "Adama"
    assert abebe.put(f"{V1}/me", json={"city": "x" * 61}).status_code == 422


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/me"), ("PUT", "/me"), ("POST", "/me/plus"), ("DELETE", "/me")])
def test_a_profile_needs_a_verified_user(client, method, path):
    assert client.request(method, V1 + path, json={}).status_code == 401


def test_plus_is_asked_for_by_the_reader_and_given_by_the_admin(abebe, db):
    assert abebe.put(f"{V1}/me", json={"digest": True}).status_code == 403
    assert abebe.post(f"{V1}/me/plus").json()["plan"] == "free"  # asking is not having
    url = f"{V1}/admin/users"
    waiting = abebe.get(url, params={"show": "requests"}, headers=ADMIN).json()
    assert [u["id"] for u in waiting] == [42]
    abebe.patch(f"{url}/42", json={"plan": "plus"}, headers=ADMIN)
    assert abebe.get(url, params={"show": "requests"}, headers=ADMIN).json() == []
    assert abebe.put(f"{V1}/me", json={"digest": True}).json()["digest"] is True
    with db() as conn:
        conn.execute("UPDATE users SET plan_until = now() - interval '1 minute'")
    me = abebe.get(f"{V1}/me").json()
    assert (me["plan"], me["digest"]) == ("free", False)


def test_plan_sets_the_question_limit_and_a_block_stops_questions(abebe):
    from app import runtime

    runtime.save(runtime.RuntimeSettings(ask_per_user_per_day=1, plus_ask_per_day=2))

    def ask():
        return abebe.post(f"{V1}/ask", json={"question": "Bank rate?"}).status_code

    assert [ask(), ask()] == [200, 429]
    users.set_plan(42, "plus", 30)
    assert [ask(), ask()] == [200, 429]
    users.set_blocked(42, True)
    assert ask() == 403
    abebe.delete(f"{V1}/me")
    assert users.profile(42)["first_name"] == ""
    assert ask() == 403  # deleting the profile does not lift the block


def test_delete_my_data(abebe):
    assert abebe.delete(f"{V1}/me").json() == {"deleted": True}
    assert users.profile(42) is None


def test_digest_goes_once_to_plus_readers_only(abebe, db, add_item, stories, monkeypatch):
    add_item("Capital", "Banks <b>raise</b> rates & fees")
    stories()
    with db() as conn:
        conn.execute("INSERT INTO users (telegram_user_id, digest) VALUES (7, true)")  # free
        conn.execute(
            """UPDATE users SET digest=true, digest_hour=
               extract(hour FROM now() AT TIME ZONE 'Africa/Addis_Ababa')"""
        )
    users.set_plan(42, "plus", None)
    seen = []

    def telegram(request):
        seen.append(__import__("json").loads(request.content))
        return httpx.Response(403)  # this reader stopped the bot

    def http():
        return httpx.Client(transport=httpx.MockTransport(telegram))

    assert digest.send_due(http()) == 0
    assert digest.send_due(http()) == 0
    assert [m["chat_id"] for m in seen] == [42]
    assert "&lt;b&gt;" in seen[0]["text"] or "<b>raise" not in seen[0]["text"]
    assert users.profile(42)["digest"] is False
