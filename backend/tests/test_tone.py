"""Tone of the coverage: a label on an outlet needs two readings and words from its own report."""

import pytest

from app import runtime
from app.pipeline import cluster, tone
from app.pipeline.llm import AIUnavailable

A = "Ethiopia finalizes eurobond exchange with its creditors"
B = "Ethiopia finalizes eurobond exchange with its creditors after a shameful delay"


def report(item_id, tone="neutral", quote="", loaded=""):
    return {"item_id": item_id, "tone": tone, "quote": quote, "loaded": loaded}


def reading(*reports, en="The eurobond exchange", am="የቦንድ ልውውጡ"):
    return {"subject_en": en, "subject_am": am, "reports": list(reports)}


ITEMS = [
    {"id": n, "source_name": name, "lang": "en", "published_at": "now", "title": title,
     "excerpt": ""}
    for n, name, title in [(1, "Capital", A), (2, "Fortune", B)]
]


@pytest.fixture
def read(monkeypatch, db):
    def run(first, second):
        asked = []

        def fake(purpose, _system, user, _schema):
            asked.append(user)
            return first if purpose == "tone" else second

        monkeypatch.setattr(tone, "call_json", fake)
        out = tone.read_tone(ITEMS)
        if len(asked) == 2:
            assert "critical" not in asked[1]  # the second reader is not led
        return {r["item_id"]: (r["tone"], r["quote"], r["loaded"]) for r in out["reports"]}

    return run


BAD = report(2, "critical", "a shameful delay", "shameful")


@pytest.mark.parametrize(
    ("one", "two", "shown"),
    [
        (BAD, BAD, ("critical", "a shameful delay", "shameful")),
        (BAD, report(2), (None, "", "")),  # the readings differ
        ({**BAD, "quote": "a disaster"}, BAD, ("critical", "a shameful delay", "shameful")),
        ({**BAD, "quote": "a disaster"}, {**BAD, "quote": ""}, (None, "", "shameful")),  # no proof
        (BAD, {**BAD, "loaded": ""}, ("critical", "a shameful delay", "")),
        ({**BAD, "loaded": "shame"}, BAD, ("critical", "a shameful delay", "")),  # half a word
        (report(2, quote="delay"), report(2), ("neutral", "", "")),
    ],
)
def test_a_label_needs_two_readings_and_real_words(read, one, two, shown):
    assert read(reading(report(1), one), reading(report(1), two)) == {
        1: ("neutral", "", ""), 2: shown}


def test_a_report_that_does_not_exist_is_ignored(read):
    assert list(read(reading(report(1), report(9)), reading(report(1), report(9)))) == [1]


@pytest.mark.parametrize("first", [None, reading(report(1), am="In English"),
                                   reading(report(1), en=" ")])
def test_nothing_is_shown_without_a_usable_answer(read, first):
    assert read(first, reading(report(1))) == {}


def two_outlets(add_item, monkeypatch, db):
    for module in (tone, cluster):
        monkeypatch.setattr(module, "ai_off_reason", lambda: None)
    yes = {"same_event": True, "confidence": "high", "reason": ""}
    monkeypatch.setattr(cluster, "call_json", lambda *_a: yes)
    add_item("Capital", A)
    add_item("Fortune", B)


def test_tone_reaches_the_story_page_and_is_read_again_when_it_grows(
    client, add_item, stories, monkeypatch, db
):
    two_outlets(add_item, monkeypatch, db)
    stories()
    asked = []
    both = reading(report(1), BAD)
    monkeypatch.setattr(tone, "call_json", lambda *a: asked.append(a) or both)
    assert tone.run_tone()["ok"] == 0  # the summary comes first
    with db() as conn:
        conn.execute("UPDATE stories SET summary_status='ok'")
    assert tone.run_tone()["ok"] == 1
    assert tone.run_tone()["ok"] == 0 and len(asked) == 2  # read once
    shown = client.get("/api/v1/clusters/1").json()["tone"]
    assert [r["tone"] for r in shown["reports"]] == ["neutral", "critical"]

    runtime.save(runtime.RuntimeSettings(show_tone=False))
    assert client.get("/api/v1/clusters/1").json()["tone"] is None
    runtime.save(runtime.RuntimeSettings())
    add_item("Fana", A + " today")
    stories()
    assert client.get("/api/v1/clusters/1").json()["tone"] is None


def test_one_outlet_gets_no_percentages(add_item, stories, monkeypatch, db):
    monkeypatch.setattr(tone, "ai_off_reason", lambda: None)
    monkeypatch.setattr(tone, "call_json", lambda *_a: pytest.fail("asked"))
    add_item("Capital", A)
    stories()
    with db() as conn:
        conn.execute("UPDATE stories SET summary_status='ok'")
    assert tone.run_tone() == {"ok": 0, "empty": 0, "pending": 0}


def test_tone_waits_when_the_ai_cannot_be_asked(add_item, stories, monkeypatch, db):
    two_outlets(add_item, monkeypatch, db)
    stories()

    def offline(*_a):
        raise AIUnavailable("offline")

    monkeypatch.setattr(tone, "call_json", offline)
    with db() as conn:
        conn.execute("UPDATE stories SET summary_status='ok'")
    assert tone.run_tone()["pending"] == 1
    with db() as conn:
        assert conn.execute("SELECT tone FROM stories").fetchone()["tone"] is None
