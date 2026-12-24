"""Different views: nobody may get words in their mouth, and one side alone is never shown."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.pipeline import views
from app.pipeline.embed import get_embedder
from app.pipeline.views import Report

NOW = datetime.now(UTC)
STORY = {"id": 1, "title_en": "Constitution amended", "summary_en": "Parliament amended it.",
         "search_en": "constitution amendment", "search_am": "ሕገ መንግሥት"}


def report(publisher="Capital", title="Constitution amendment debate", kind="local", days=1, n=0):
    return Report(publisher, kind, title, "", f"https://{publisher}.example/{title}/{n}", "en",
                  NOW - timedelta(days=days))


def view(stance, item_id=1, group="government", **extra):
    return {"item_id": item_id, "group": group, "stance": stance, "holder_en": "The ministry",
            "holder_am": "ሚኒስቴሩ", "view_en": "It is good.", "view_am": "ጥሩ ነው።", **extra}


@pytest.fixture
def ai(monkeypatch, db):
    def set_up(found, wrong=(), decision="the amendment", read=None):
        """read: the stances the checker sees, when they differ from the draft."""
        checked = [{"number": n, "stance": stance, "problem": "not said" if n in wrong else ""}
                   for n, stance in enumerate(read or [v["stance"] for v in found], 1)]
        replies = {"views": {"decision": decision, "views": found},
                   "views_check": {"checked": checked}}

        def call(purpose, _system, text, _schema):
            assert purpose == "views" or "supports" not in text  # the checker is not led
            return replies[purpose]

        monkeypatch.setattr(views, "call_json", call)
        return views.extract(STORY, [report(), report("Fortune")])

    return set_up


BOTH = [view("supports"), view("opposes", 2, "opposition")]


@pytest.mark.parametrize(
    ("found", "wrong", "shown"),
    [
        (BOTH, [], ["supports", "opposes"]),
        ([view("supports"), view("supports", 2, "residents")], [], []),  # one side only
        (BOTH, [2], []),  # the other side was not really said
        ([BOTH[0], view("opposes", 9)], [], []),  # a report that does not exist
        ([BOTH[0], view("opposes", 2, view_am="It is bad.")], [], []),  # not in Amharic
        ([BOTH[0], view("opposes", 2, holder_en=" ")], [], []),  # nobody said it
        ([*BOTH, view("supports", 2)], [], ["supports", "opposes"]),  # no side counts double
        ([BOTH[0], view("mixed", 2, "residents")], [], []),  # nobody is against it
        ([], [], []),
    ],
)
def test_only_checked_views_of_more_than_one_side_are_shown(ai, found, wrong, shown):
    assert [v["stance"] for v in ai(found, wrong)] == shown


def test_an_event_has_no_sides(ai):
    """Live mistake: "seven people die of hunger" showed the TPLF, asking for help, as in favour."""
    assert ai(BOTH, decision="") == []
    assert ai(BOTH, read=["none", "opposes"]) == []


def test_a_view_is_dropped_when_the_checker_reads_another_stance_or_skips_it(ai):
    three = [*BOTH, view("opposes", 2, "experts")]
    assert len(ai(three)) == 3
    assert [v["group"] for v in ai(three, read=["supports", "opposes", "mixed"])] == [
        "government", "opposition"]
    assert len(ai(three, read=["supports", "opposes"])) == 2


@pytest.mark.parametrize("name", ["Fortune", "Fortune editorial"])
def test_an_outlet_is_never_called_the_opposition(ai, name):
    against = view("opposes", 2, "opposition", holder_en=name, holder_am="Fortune")
    assert ai([BOTH[0], against])[1]["group"] == "commentators"


def test_every_outlet_gets_a_turn_and_state_media_only_two():
    vec = get_embedder().embed(["Constitution amendment debate"], ["en"])[0]
    found = [report("Fana", kind="state", n=n) for n in range(5)]
    found += [report("Capital", n=n) for n in range(5)]
    found += [report("Reporter", "What the constitution means for land")]
    found += [report("Old", days=90), report("Shega", "Football results")]
    names = [r.publisher for r in views.choose(vec, [], found, "constitution amendment")]
    assert sorted(names) == ["Capital", "Capital", "Fana", "Fana", "Reporter"]


def test_a_dead_outlet_does_not_stop_the_search(monkeypatch):
    feed = ("<rss><channel><item><title>Constitution amendment</title><link>https://a.example/1"
            "</link><pubDate>Thu, 24 Dec 2026 08:00:00 GMT</pubDate></item></channel></rss>")

    def get(_client, url, once_within):
        if "birrmetrics" in url:
            return httpx.Response(200, content=feed.encode())
        raise httpx.ConnectTimeout("slow")

    monkeypatch.setattr(views.fetch, "get", get)
    with httpx.Client() as client:
        found = views.search(client, {"en": "constitution", "am": ""})
    assert [r.publisher for r in found] == ["Birr Metrics"]


def test_views_reach_the_story_page_and_can_be_removed(
    client, add_item, stories, db, monkeypatch
):
    admin = {"X-Admin-Secret": "test-secret-long-enough"}
    add_item("Capital", "Constitution amended")
    stories()
    with db() as conn:
        conn.execute("UPDATE stories SET summary_status='ok', title_en='T', summary_en='S', "
                     "search_en='constitution'")
    assert client.post("/api/v1/admin/stories/1/views", headers=admin).status_code == 202
    monkeypatch.setattr(views, "ai_off_reason", lambda: None)
    monkeypatch.setattr(views, "find_views", lambda *_a: (BOTH, [report(), report("Fortune")]))
    assert views.run_views()["ok"] == 1
    assert views.run_views()["ok"] == 0  # done, so not asked again
    out = client.get("/api/v1/clusters/1").json()["views"]
    assert [(v["stance"], v["publisher"]) for v in out] == [
        ("supports", "Capital"), ("opposes", "Fortune")]
    card = client.get("/api/v1/feed").json()["stories"][0]
    assert card["has_views"] and card["reports"] == 1
    client.delete("/api/v1/admin/stories/1/views", headers=admin)
    assert client.get("/api/v1/clusters/1").json()["views"] == []


@pytest.mark.parametrize(("disputed", "status"), [(True, "pending"), (False, "none")])
def test_only_disputed_stories_are_searched(db, add_item, stories, monkeypatch, disputed, status):
    from app.pipeline import summarize

    add_item("Capital", "Constitution amended")
    stories()
    draft = {"title_en": "T", "title_am": "ር", "summary_en": "S", "summary_am": "ማ",
             "differs_en": "", "differs_am": "", "topic": "other", "is_news": True,
             "disputed": disputed, "search_en": "constitution", "search_am": "ሕገ",
             "cited_item_ids": [1]}
    good = {"faithful": True, "unsupported_claims": []}
    monkeypatch.setattr(summarize, "ai_off_reason", lambda: None)
    monkeypatch.setattr(summarize, "call_json",
                        lambda purpose, *_a: draft if purpose == "summarize" else good)
    summarize.run_summaries()
    with db() as conn:
        assert conn.execute("SELECT views_status FROM stories").fetchone()["views_status"] == status
