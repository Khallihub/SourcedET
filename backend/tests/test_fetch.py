"""Downloading pages from sites that are slow, broken or do not want robots."""

import httpx
import pytest

from app.ingest import fetch

URL = "https://news.example/feed"


@pytest.fixture
def site(monkeypatch):
    """site(answer, robots) gives get(); answer(n) builds the n-th reply. Pauses are recorded."""
    monkeypatch.setattr(fetch, "check_public", lambda url: None)
    monkeypatch.setattr(fetch, "_robots", {})
    pauses, asked = [], []
    monkeypatch.setattr(fetch.time, "sleep", pauses.append)

    def build(answer, robots=None):
        def handle(request):
            if request.url.path == "/robots.txt":
                return robots or httpx.Response(404)
            asked.append(str(request.url))
            out = answer(len(asked))
            if isinstance(out, Exception):
                raise out
            return out

        client = httpx.Client(transport=httpx.MockTransport(handle))
        return lambda url=URL: fetch.get(client, url)

    build.pauses, build.asked = pauses, asked
    return build


@pytest.mark.parametrize(
    "problem", [httpx.ReadTimeout("slow"), httpx.Response(503), httpx.Response(429)]
)
def test_a_passing_problem_is_tried_again(site, problem):
    get = site(lambda n: problem if n < 3 else httpx.Response(200, text="news"))
    assert get().text == "news"
    assert site.pauses == [2, 6]


@pytest.mark.parametrize(("status", "tries"), [(503, 3), (404, 1), (403, 1), (302, 1)])
def test_it_gives_up(site, status, tries):
    with pytest.raises(httpx.HTTPStatusError):
        site(lambda n: httpx.Response(status))()
    assert len(site.asked) == tries


def test_a_long_requested_wait_is_left_for_the_next_round(site):
    with pytest.raises(httpx.HTTPStatusError):
        site(lambda n: httpx.Response(429, headers={"Retry-After": "3600"}))()
    assert site.pauses == [] and len(site.asked) == 1


def test_a_dripping_page_is_cut_off(site, monkeypatch):
    monkeypatch.setattr(fetch, "MAX_SECONDS", -1)
    with pytest.raises(ValueError, match="too long"):
        site(lambda n: httpx.Response(200, text="x"), httpx.Response(404))()


def test_robots_rules_are_followed(site):
    rules = httpx.Response(200, text="User-agent: *\nDisallow: /private")
    get = site(lambda n: httpx.Response(200, text="news"), rules)
    assert get().text == "news"
    with pytest.raises(ValueError, match="robots.txt"):
        get("https://news.example/private/1")
    assert site.asked == [URL]


def test_unreadable_robots_rules_mean_wait(site):
    with pytest.raises(httpx.HTTPStatusError):
        site(lambda n: httpx.Response(200, text="news"), httpx.Response(500))()
    assert site.asked == []


@pytest.mark.parametrize(
    ("failures", "minutes_ago", "due"),
    [(0, 11, True), (0, 9, False), (1, 11, True), (3, 39, False), (3, 41, True),
     (30, 359, False), (30, 361, True)],
)
def test_a_failing_source_is_asked_less_often(db, failures, minutes_ago, due):
    from app.ingest.runner import DUE, insert_source

    with db() as conn:
        insert_source(conn, {"id": "a", "publisher": "A", "name": "A", "type": "rss", "url": "x",
                             "lang": "en", "fetch_minutes": 10})
        conn.execute(
            "UPDATE sources SET failures=%s, last_fetched_at=now() - make_interval(mins => %s)",
            (failures, minutes_ago),
        )
        assert bool(conn.execute(f"SELECT 1 FROM sources WHERE {DUE}").fetchone()) is due


def test_failures_count_up_and_reset(db, monkeypatch):
    from app.ingest import runner

    monkeypatch.setattr(runner, "seed_sources", lambda: None)
    with db() as conn:
        runner.insert_source(conn, {"id": "a", "publisher": "A", "name": "A", "type": "rss",
                                    "url": "x", "lang": "en"})

    def failures():
        with db() as conn:
            return conn.execute("SELECT failures FROM sources").fetchone()["failures"]

    def broken(*_a):
        raise ValueError("down")

    monkeypatch.setattr(runner, "fetch_source", broken)
    runner.run_ingest()
    runner.run_ingest()
    assert failures() == 2
    monkeypatch.setattr(runner, "fetch_source", lambda *_a: [])
    runner.run_ingest()
    assert failures() == 0
