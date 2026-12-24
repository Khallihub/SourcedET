import logging

import pytest

from app.api import protect

ADMIN = "/api/v1/admin/overview"
GOOD = {"X-Admin-Secret": "test-secret-long-enough"}


def test_errors_share_one_shape_and_keep_what_was_sent_private(client):
    for path, status in (("/api/v1/clusters/999", 404), ("/api/v1/me", 401), ("/nowhere", 404)):
        out = client.get(path)
        assert out.status_code == status and isinstance(out.json()["detail"], str)
        assert out.json()["request_id"] == out.headers["X-Request-ID"]
    out = client.get("/api/v1/clusters/my-secret")
    assert out.status_code == 422 and "my-secret" not in out.text
    assert out.json()["detail"][0]["msg"]


def test_a_crash_shows_an_id_but_no_details(client, monkeypatch, caplog):
    def broken():
        raise RuntimeError("password=hunter2")

    monkeypatch.setattr("app.runtime.load", broken)
    with caplog.at_level(logging.ERROR):
        out = client.get("/api/v1/config", headers={"Origin": "http://localhost:3001"})
    assert out.status_code == 500 and "hunter2" not in out.text
    assert "access-control-allow-origin" in out.headers  # the browser may read it
    assert any(getattr(r, "request_id", "") == out.json()["request_id"] for r in caplog.records)


def test_guessing_the_admin_secret_is_stopped(client):
    codes = [client.get(ADMIN, headers={"X-Admin-Secret": "guess"}).status_code
             for _ in range(protect.wrong_secrets.count + 1)]
    assert codes[-2:] == [403, 429]
    assert client.get(ADMIN, headers=GOOD).status_code == 429  # a lucky guess gets nothing either
    assert client.get("/api/v1/feed").status_code == 200  # readers are not affected
    other = {**GOOD, "X-Forwarded-For": "1.2.3.4, 5.6.7.8"}
    assert client.get(ADMIN, headers=other).status_code == 200


def test_the_limit_is_per_real_address(client, monkeypatch):
    monkeypatch.setattr(protect.requests, "count", 2)

    def call(forwarded):
        return client.get("/api/v1/config", headers={"X-Forwarded-For": forwarded})

    assert [call(f"{n}.0.0.1, 5.6.7.8").status_code for n in range(3)] == [200, 200, 429]
    assert call("5.6.7.8").headers["Retry-After"] == "60"
    assert call("9.9.9.9").status_code == 200


def test_old_hits_are_forgotten(monkeypatch):
    now = 1000.0
    monkeypatch.setattr(protect.time, "monotonic", lambda: now)
    limit = protect.Limit(1, 60)
    limit.add("a")
    assert limit.full("a")
    now += 61
    assert not limit.full("a")


@pytest.mark.parametrize(("works", "status"), [(True, 200), (False, 503)])
def test_ready_only_with_a_database(client, monkeypatch, works, status):
    from psycopg_pool import PoolTimeout

    class Down:
        def connection(self, timeout):
            raise PoolTimeout("no connection")

    if not works:
        monkeypatch.setattr("app.api.main.get_pool", lambda: Down())
    assert client.get("/readyz").status_code == status
