import time
from pathlib import Path

import pytest

from app.ingest.filters import skip_reason
from app.ingest.normalize import clean_text, detect_lang, make_excerpt, to_utc_iso
from app.ingest.telegram import _title_from_text, parse_channel_html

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


def test_future_dates_are_pulled_back_to_now():
    assert to_utc_iso("2099-01-01T00:00:00Z") < "2099"


def test_rss_dates_ignore_the_server_time_zone(monkeypatch):
    from app.ingest.rss import _entry_date

    monkeypatch.setenv("TZ", "Africa/Addis_Ababa")
    time.tzset()
    try:
        entry = {"published_parsed": time.strptime("2026-12-20 10:00", "%Y-%m-%d %H:%M")}
        assert _entry_date(entry) == "2026-12-20T10:00:00Z"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_parse_telegram_preview():
    html = (FIXTURES / "tg_channel.html").read_text(encoding="utf-8")
    items = parse_channel_html("tg-test", "examplechannel", html, "am")
    # Dropped: the photo-only post, the post with a phone number, the missing-person notice.
    assert [i.url.rsplit("/", 1)[1] for i in items] == ["102", "105"]
    assert items[0].lang == "en"
    assert items[0].published_at == "2026-12-24T04:00:00Z"
    assert items[1].title == "Exceptional El Niño to prolong Ethiopia’s drought, agency says"
    assert items[1].excerpt == "Rain is late in 4 regions."


@pytest.mark.parametrize(
    ("raw", "title"),
    [
        ("#Daily_Brief : #UN Council extends mission", "UN Council extends mission"),
        ("#Amhara\n\nእሳት በደቡብ ወሎ ዞን ጉዳት አደረሰ።", "እሳት በደቡብ ወሎ ዞን ጉዳት አደረሰ።"),
        ("💥\nBank profits climb", "Bank profits climb"),
        ("FOREIGN EXCHANGE AUCTION NO. 35\nRESULTS", "FOREIGN EXCHANGE AUCTION NO. 35"),
        ("𝗘𝘁𝗵𝗶𝗼 𝗧𝗲𝗹𝗲𝗰𝗼𝗺 grows", "Ethio Telecom grows"),
        ("https://youtu.be/K0i0phiS4ws", ""),
        ("Gold overtook coffee at 31.9pc. The change is new.", "Gold overtook coffee at 31.9pc."),
        ("The case of Danidan and G. R. Energy", "The case of Danidan and G. R. Energy"),
    ],
)
def test_titles_from_real_post_shapes(raw, title):
    assert _title_from_text(raw) == title


def test_filters():
    assert skip_reason("x", "#Advertisement Success has an address") == "advert"
    assert skip_reason("x", "#MissingPerson አቶ …") == "private person"
    assert skip_reason("SOS Sahel INVITATION TO BID", "") == "tender or job ad"
    assert skip_reason("Regulator fines radio station", "Regulator fines station over ads") is None


def test_same_outlet_repeat_is_dropped_but_other_outlets_are_kept(add_item):
    assert add_item("Capital", "Ethiopia finalizes $1B eurobond") == 1
    assert add_item("Capital", "𝗘𝘁𝗵𝗶𝗼𝗽𝗶𝗮 finalizes $1B Eurobond!") == 0
    assert add_item("Fortune", "Ethiopia finalizes $1B eurobond") == 1
    assert add_item("Capital", "Ethiopia finalizes $1B eurobond", at="2026-12-10T05:00:00Z") == 1
