from pathlib import Path

from app.ingest.normalize import clean_text, detect_lang, make_excerpt, to_utc_iso
from app.ingest.telegram import parse_channel_html

FIXTURES = Path(__file__).parent / "fixtures"


def test_detect_lang():
    assert detect_lang("ብሔራዊ ባንክ አዲስ መመሪያ አወጣ") == "am"
    assert detect_lang("National Bank issues new directive") == "en"


def test_phone_numbers_are_removed():
    assert "0911" not in clean_text("Call 0911 234 567 now")
    assert "251" not in clean_text("Call +251 911 234567 now")


def test_excerpt_is_short():
    assert len(make_excerpt("word " * 500)) <= 401


def test_dates_become_utc():
    assert to_utc_iso("2026-12-24T07:00:00+03:00") == "2026-12-24T04:00:00Z"


def test_parse_telegram_preview():
    html = (FIXTURES / "tg_channel.html").read_text(encoding="utf-8")
    items = parse_channel_html("tg-test", "examplechannel", html, "am")
    assert len(items) == 2  # photo-only post skipped
    am, en = items
    assert am.url == "https://t.me/examplechannel/101"
    assert am.lang == "am"
    assert am.title.endswith("።")
    assert "0911" not in am.excerpt
    assert en.lang == "en"
    assert en.published_at == "2026-12-24T04:00:00Z"
