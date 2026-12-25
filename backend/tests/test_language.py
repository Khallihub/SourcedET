import pytest

from app.pipeline import ask, summarize
from app.pipeline.language import language_of, language_problem

REPORTS = "የባንኩ ሪፖርት paid-up capital Chitipa Safaricom"


@pytest.mark.parametrize(
    ("text", "lang", "fine"),
    [
        ("ባንኩ ትርፍ አስመዘገበ [12]።", "am", True),
        ("The bank made a profit [12].", "en", True),
        ("ባንኩ የpaid-up ካፒታሉን አሳደገ", "am", True),  # the report says it that way
        ("ኩባንያው Safaricom በ GDP ላይ ሪፖርት አወጣ", "am", True),
        ("", "am", True),
        ("Tax receipts grew before the reform", "am", False),
        ("ባንኩ ትርፍ አስመዘገበ", "en", False),
        ("ሰፈሮች በድሮን ጥቃት እንደተ hedef ዎች ተዘግቧል", "am", False),
        ("ሰፈሮች እንደተhedefዎች ተዘግቧል", "am", False),
        ("ባንኩ прибыль አስመዘገበ", "am", False),
        ("The bank made a 利润 this year", "en", False),
    ],
)
def test_text_must_be_in_its_language(text, lang, fine):
    assert (language_problem(text, lang, REPORTS) is None) is fine


def test_any_amharic_makes_an_amharic_question():
    assert language_of("ስለ Carrefour Ethiopia expansion ንገረኝ") == "am"
    assert language_of("What is Carrefour doing?") == "en"


@pytest.mark.parametrize(("replies", "status", "audits"), [
    (["ወለድ 18 በመቶ ሆነ።", "It rose to 18."], "answered", 1),
    (["ወለድ 18 በመቶ ሆነ።", "ወለድ 18 በመቶ ሆነ።"], "declined", 2),
])
def test_an_answer_in_the_wrong_language_gets_one_more_try(
    db, add_item, stories, monkeypatch, replies, status, audits
):
    add_item("Capital", "National Bank raises the policy interest rate")
    stories()
    left = list(replies)

    def fake(purpose, *_a, **_k):
        if purpose == "ask":
            return {"answerable": True, "answer": left.pop(0), "cited_item_ids": [1]}
        return {"faithful": True, "unsupported_claims": []}

    monkeypatch.setattr(ask, "call_json", fake)
    assert ask.answer("National Bank policy interest rate")["status"] == status
    with db() as conn:
        assert conn.execute("SELECT count(*) AS n FROM ai_audit_events").fetchone()["n"] == audits


@pytest.mark.parametrize(("second", "shown"), [("ባንኩ ወለድ ጨመረ", True), ("Still English", False)])
def test_a_summary_in_the_wrong_language_is_never_shown(db, monkeypatch, second, shown):
    draft = {"title_en": "Rate rises", "title_am": "ወለድ ጨመረ", "summary_en": "It rose.",
             "differs_en": "", "differs_am": "", "topic": "banking", "is_news": True,
             "coverage": [], "cited_item_ids": [1]}
    replies = [{**draft, "summary_am": "It rose."}, {**draft, "summary_am": second}]

    def fake(purpose, *_a, **_k):
        if purpose == "summarize":
            return replies.pop(0)
        return {"faithful": True, "unsupported_claims": []}

    monkeypatch.setattr(summarize, "call_json", fake)
    item = {"id": 1, "title": "Rate", "excerpt": "", "lang": "en", "published_at": "2026-12-24",
            "source_name": "Capital"}
    out = summarize.summarize_story([item])
    assert (out is not None) is shown
