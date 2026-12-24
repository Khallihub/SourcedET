import pytest

ADMIN = {"X-Admin-Secret": "test-secret-long-enough"}
URL = "/api/v1/admin"
FEED = {"name": "Test Feed", "publisher": "Test", "type": "rss",
        "url": "https://example.com/feed", "lang": "en"}
STORY = "Ethiopia finalizes one billion dollar eurobond exchange agreement"


@pytest.fixture
def panel(client):
    client.headers.update(ADMIN)
    return client


def test_every_admin_endpoint_needs_the_secret(client):
    from app.api.admin import router

    for route in router.routes:
        path = route.path.format(source_id="x", story_id=1, item_id=1, user_id=1)
        for method in route.methods:
            assert client.request(method, path).status_code == 403, f"{method} {path}"


def test_a_short_secret_keeps_the_panel_off(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "admin_secret", "")
    assert client.get(f"{URL}/overview", headers={"X-Admin-Secret": ""}).status_code == 403


def test_add_edit_and_remove_a_source(panel):
    before = len(panel.get(f"{URL}/sources").json()["sources"])
    source_id = panel.post(f"{URL}/sources", json=FEED).json()["id"]
    assert panel.post(f"{URL}/sources", json=FEED).status_code == 409
    changed = {**FEED, "enabled": False, "fetch_minutes": 30}
    assert panel.put(f"{URL}/sources/{source_id}", json=changed).status_code == 200
    row = next(s for s in panel.get(f"{URL}/sources").json()["sources"] if s["id"] == source_id)
    assert (row["enabled"], row["fetch_minutes"]) == (False, 30)
    assert panel.delete(f"{URL}/sources/{source_id}").status_code == 200
    assert len(panel.get(f"{URL}/sources").json()["sources"]) == before


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("https://t.me/s/addisstandardeng", "addisstandardeng"),
        ("@EBCNEWSNOW", "EBCNEWSNOW"),
        ("-1001234567890", "-1001234567890"),
    ],
)
def test_telegram_names_are_tidied(typed, stored):
    from app.ingest.plugins import PLUGINS

    assert PLUGINS["telegram"].clean_url(typed) == stored


@pytest.mark.parametrize("bad", [{"type": "ftp"}, {"type": "telegram", "url": "no spaces!"}])
def test_bad_sources_are_refused(panel, bad):
    assert panel.post(f"{URL}/sources", json={**FEED, **bad}).status_code == 422


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:5433/", "http://169.254.169.254/latest", "http://localhost/"]
)
def test_preview_cannot_reach_the_private_network(panel, url):
    out = panel.post(f"{URL}/sources/preview", json={**FEED, "url": url})
    assert out.status_code == 422


def test_removing_a_source_keeps_other_outlets_reports(panel, add_item, stories):
    add_item("Capital", STORY)
    add_item("Fortune", STORY + ".")
    add_item("Capital", "Coffee exports reach a new record this season")
    assert stories()["auto"] == 1
    assert panel.delete(f"{URL}/sources/capital").json() == {"removed_items": 2}
    left = panel.get("/api/v1/feed").json()["stories"]
    assert [s["headline"] for s in left] == [STORY + "."]


def test_split_a_wrong_group(panel, add_item, stories):
    add_item("Capital", STORY)
    add_item("Fortune", STORY + ".")
    stories()
    story = panel.get(f"{URL}/stories", params={"grouped": True}).json()[0]
    split = f"{URL}/stories/{story['id']}/split/{story['items'][1]['id']}"
    assert panel.post(split).status_code == 201
    assert panel.get(f"{URL}/stories", params={"grouped": True}).json() == []
    assert len(panel.get("/api/v1/feed").json()["stories"]) == 2
    assert panel.post(split).status_code == 404


def test_hidden_stories_leave_the_feed(panel, add_item, stories):
    add_item("Capital", STORY)
    stories()
    story_id = panel.get("/api/v1/feed").json()["stories"][0]["id"]
    panel.patch(f"{URL}/stories/{story_id}", json={"hidden": True})
    assert panel.get("/api/v1/feed").json()["stories"] == []
    assert panel.get(f"/api/v1/clusters/{story_id}").status_code == 404
    panel.patch(f"{URL}/stories/{story_id}", json={"hidden": False})
    assert len(panel.get("/api/v1/feed").json()["stories"]) == 1


def test_settings_are_checked_and_used(panel):
    s = panel.get(f"{URL}/settings").json()["settings"]
    assert panel.put(f"{URL}/settings", json={**s, "topics": ["agriculture"]}).status_code == 200
    assert panel.get("/api/v1/config").json()["topics"] == ["agriculture"]
    for bad in ({"sim_ask_llm": 0.9, "sim_auto_merge": 0.5}, {"topics": ["x"]}, {"typo": 1}):
        assert panel.put(f"{URL}/settings", json={**s, **bad}).status_code == 422


def test_blocked_words_and_pausing_apply_to_the_next_fetch(panel, db, monkeypatch):
    from app import worker
    from app.ingest import runner
    from app.ingest.normalize import RawItem

    def fake(src, client, known):
        n = src["id"]
        now = "2026-12-24T05:00:00Z"
        return [RawItem(n, f"https://{n}/1", f"{n} real story", "", now, "en"),
                RawItem(n, f"https://{n}/2", f"{n} Betting bonus", "", now, "en")]

    monkeypatch.setattr(runner, "fetch_source", fake)
    s = panel.get(f"{URL}/settings").json()["settings"]
    panel.put(f"{URL}/settings", json={**s, "blocked_words": ["betting"]})
    with db() as conn:
        conn.execute("UPDATE sources SET enabled = (id IN ('tg-fana', 'tg-ebc'))")

    assert worker.tick()["ingest"] == {"tg-ebc": 1, "tg-fana": 1}
    assert worker.tick() is None  # nothing is due yet
    assert panel.post(f"{URL}/ingest").status_code == 202
    assert worker.tick()["ingest"] == {"tg-ebc": 0, "tg-fana": 0}  # asked for, nothing new
    assert worker.tick() is None  # the request ran once
