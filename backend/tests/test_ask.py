import pytest

from app.pipeline import ask
from app.pipeline.llm import AIUnavailable

STORY = "National Bank raises the policy interest rate to 18 percent"
GOOD = {"faithful": True, "unsupported_claims": []}
DRAFT = {"answerable": True, "answer": "It rose to 18 percent.", "cited_item_ids": [1]}


def run(monkeypatch, draft, check=GOOD, question="National Bank policy interest rate"):
    calls = []

    def fake(purpose, *_a, **_k):
        calls.append(purpose)
        out = draft if purpose == "ask" else check
        if isinstance(out, Exception):
            raise out
        return out

    monkeypatch.setattr(ask, "call_json", fake)
    return ask.answer(question), calls


@pytest.fixture(autouse=True)
def one_story(add_item, stories):
    add_item("Capital", STORY)
    stories()


def test_answer_comes_with_its_source(monkeypatch):
    out, _ = run(monkeypatch, DRAFT)
    assert out["status"] == "answered"
    assert out["citations"][0]["url"] == "https://a/1"


def test_nothing_close_enough_means_no_guess_and_no_ai_call(monkeypatch):
    out, calls = run(monkeypatch, DRAFT, question="ዛሬ እግር ኳስ ማን አሸነፈ")
    assert out == {"status": "declined", "answer": None, "citations": []}
    assert calls == []


def test_a_question_about_one_story_stays_inside_it(monkeypatch, add_item, stories):
    add_item("Fortune", "Coffee exports reach a record high this season")
    stories()
    assert [r["id"] for r in ask.find_reports("What happened?", 0.18, 14, story_id=2)] == [2]


@pytest.mark.parametrize(
    ("draft", "check", "status"),
    [
        ({**DRAFT, "answerable": False}, GOOD, "declined"),
        ({**DRAFT, "cited_item_ids": []}, GOOD, "declined"),
        ({**DRAFT, "cited_item_ids": [1, 99]}, GOOD, "declined"),
        ({**DRAFT, "answer": "It rose [1]. It fell [7]."}, GOOD, "declined"),
        (DRAFT, {"faithful": False, "unsupported_claims": ["18"]}, "declined"),
        (DRAFT, None, "declined"),
        (None, GOOD, "declined"),
        (AIUnavailable("offline"), GOOD, "unavailable"),
    ],
)
def test_any_doubt_gives_no_answer(monkeypatch, draft, check, status):
    out, _ = run(monkeypatch, draft, check)
    assert out["status"] == status and out["answer"] is None


def test_daily_question_limit(client, monkeypatch):
    from app import runtime
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "allow_dev_auth", True)
    runtime.save(runtime.RuntimeSettings(ask_per_user_per_day=2))
    codes = [client.post("/api/v1/ask", json={"question": "Bank rate?"}).status_code
             for _ in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.parametrize(
    ("question", "general"),
    [
        ("What is the latest news from Ethiopia today?", True),
        ("What’s happening today?", True),
        ("የዛሬ ዋና ዋና ዜናዎች ምንድን ናቸው?", True),
        ("ዛሬ ምን አዲስ ነገር አለ?", True),
        ("What is the latest news about coffee?", False),
        ("Who won the World Cup in 2030?", False),
        ("What is it about?", False),
        ("ስለ ብሔራዊ ባንክ አዲስ ዜና አለ?", False),
    ],
)
def test_only_questions_without_a_subject_are_general(question, general):
    assert ask.asks_for_the_news(question) is general


def test_the_latest_news_starts_with_what_most_outlets_carried(monkeypatch, add_item, stories, db):
    add_item("Fortune", "Coffee exports reach a record high this season")
    add_item("Fana", STORY)
    add_item("EBC", "An old story", at="2026-01-01T00:00:00+00:00")
    stories()
    assert [r["title"] for r in ask.main_stories()] == [
        STORY, "Coffee exports reach a record high this season"]
    out, calls = run(monkeypatch, DRAFT, question="What is the latest news?")
    assert out["status"] == "answered" and calls == ["ask", "faithfulness"]
    with db() as conn:
        conn.execute("UPDATE stories SET hidden = true")
    assert run(monkeypatch, DRAFT, question="What is the latest news?")[0]["status"] == "declined"
