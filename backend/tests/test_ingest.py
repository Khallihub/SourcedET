import time
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.ingest.filters import skip_reason
from app.ingest.normalize import clean_text, detect_lang, make_excerpt, to_utc_iso
from app.ingest.telegram import (
    _message_url,
    _title_from_text,
    fetch_channel_messages,
    message_to_item,
)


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


def test_fetch_telegram_messages_with_mock_client(monkeypatch):
    from app.ingest import telegram

    eat = timezone(timedelta(hours=3))
    messages = [
        SimpleNamespace(
            id=101,
            raw_text="ብሔራዊ ባንክ አዲስ መመሪያ አወጣ። መመሪያው ከነገ ጀምሮ ተግባራዊ ይሆናል። ለመረጃ 0911 234 567 ይደውሉ",
            date=datetime(2026, 12, 24, 6, 30, tzinfo=UTC),
        ),
        SimpleNamespace(
            id=102,
            raw_text=(
                "Ethio Telecom announces new mobile data packages. Prices take effect on Monday."
            ),
            date=datetime(2026, 12, 24, 7, 0, tzinfo=eat),
        ),
        SimpleNamespace(id=103, raw_text="", date=datetime(2026, 12, 24, 7, 5, tzinfo=eat)),
        SimpleNamespace(
            id=104,
            raw_text=(
                "#MissingPerson\n"
                "A 60-year-old person was last seen near the market on Monday morning."
            ),
            date=datetime(2026, 12, 24, 7, 10, tzinfo=eat),
        ),
        SimpleNamespace(
            id=105,
            raw_text=(
                "News: Exceptional #El_Niño to prolong #Ethiopia’s drought, agency says\n\n"
                "Rain is late in 4 regions."
            ),
            date=datetime(2026, 12, 24, 7, 20, tzinfo=eat),
        ),
    ]

    class FakeClient:
        def __init__(self):
            self.connected = False

        def is_connected(self):
            return self.connected

        async def connect(self):
            self.connected = True

        async def disconnect(self):
            self.connected = False

        async def is_user_authorized(self):
            return True

        async def get_entity(self, ref):
            if ref == -1001234567890:
                return SimpleNamespace(id=1234567890, username=None)
            return SimpleNamespace(id=999, username="examplechannel")

        async def iter_messages(self, entity, limit):
            assert limit == 5
            for msg in messages:
                yield msg

    fake = FakeClient()
    monkeypatch.setattr(telegram, "_build_client", lambda: fake)

    with telegram.reuse_session():
        items = fetch_channel_messages("tg-test", "examplechannel", "am", limit=5)
        private_items = fetch_channel_messages("tg-priv", "-1001234567890", "en", limit=5)

    assert not fake.is_connected()
    # Dropped: photo-only/empty (103), phone number (101), missing-person notice (104).
    assert [i.url.rsplit("/", 1)[1] for i in items] == ["102", "105"]
    assert items[0].url == "https://t.me/examplechannel/102"
    assert items[0].lang == "en"
    assert items[0].published_at == "2026-12-24T04:00:00Z"
    assert items[1].title == "Exceptional El Niño to prolong Ethiopia’s drought, agency says"
    assert items[1].excerpt == "Rain is late in 4 regions."
    assert private_items[0].url == "https://t.me/c/1234567890/102"


def test_telegram_requires_credentials_and_formats_urls(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "telegram_api_id", 0)
    monkeypatch.setattr(get_settings(), "telegram_api_hash", "")
    with pytest.raises(RuntimeError, match="TELEGRAM_API_ID"):
        fetch_channel_messages("tg-test", "examplechannel", "en")

    assert _message_url(SimpleNamespace(id=42, username="fana"), "fana", 7) == "https://t.me/fana/7"
    assert _message_url(SimpleNamespace(id=42, username=None), "-10042", 7) == "https://t.me/c/42/7"
    assert message_to_item("t", "https://t.me/c/1/2", "", None, "en") is None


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


@pytest.mark.parametrize(
    ("raw", "kept"),
    [
        ("https://cdn.example.com/a.jpg", True),
        ("/a.jpg", True),  # relative to the page
        ("http://cdn.example.com/a.jpg", False),
        ("javascript:alert(1)", False),
        ("data:image/png;base64,AAAA", False),
        ("", None),
    ],
)
def test_only_https_pictures_are_linked(raw, kept):
    from app.ingest.normalize import image_link

    if kept is not None:
        assert bool(image_link(raw, "https://example.com/news/1")) == kept
    assert image_link("") is None


def test_pictures_from_rss():
    from app.ingest.rss import parse_feed

    feed = b"""<rss version="2.0"><channel><title>x</title><item><title>Coffee exports rise</title>
      <link>https://a.example/1</link>
      <description>&lt;img src="https://a.example/p.gif" width="1"/&gt;
      &lt;img src="https://a.example/2.jpg"/&gt; Text</description></item></channel></rss>"""
    assert parse_feed("r", feed, "en")[0].image == "https://a.example/2.jpg"


def test_a_newer_picture_link_replaces_the_old_one(client, add_item, stories, db):
    from app import runtime
    from app.ingest.normalize import RawItem
    from app.ingest.runner import store_items

    add_item("Fana", "Coffee exports rise")
    stories()
    at = to_utc_iso(None)
    for n in (1, 2):
        item = RawItem("fana", "https://a/1", "Coffee exports rise", "", at, "en",
                       f"https://p.example/{n}.jpg")
        with db() as conn:
            assert store_items(conn, "Fana", [item]) == 0
    image = {"url": "https://p.example/2.jpg", "source": "Fana"}
    assert client.get("/api/v1/feed").json()["stories"][0]["image"] == image
    runtime.save(runtime.RuntimeSettings(show_images=False))
    assert client.get("/api/v1/feed").json()["stories"][0]["image"] is None
    assert client.get("/api/v1/clusters/1").json()["items"][0]["image_url"] is None
