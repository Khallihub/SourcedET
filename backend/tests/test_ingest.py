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


@pytest.mark.parametrize(
    "text",
    [
        "0911234567", "0712 345 678", "07-12-34-56-78", "+251 (0)11 551 7700", "+251115517700",
        "00251 911 23 45 67", "011 551 7700", "(011) 551-7700", "0 911 234 567", "251911234567",
        "news.desk+tips@example.com.et",
    ],
)
def test_contact_details_are_hidden(text):
    out = clean_text(f"Contact {text}, please")
    assert out in ("Contact [phone removed], please", "Contact [email removed], please")


@pytest.mark.parametrize(
    "text",
    [
        "513,000,000 birr", "1,250,000.75 birr", "0.123456789 percent", "in 2018-2019 and 2026",
        "251 million people", "ref 20261224001234567", "1 000 000 000 birr", "from 08:00 to 17:00",
        "3.011551770012", "10,011,551,770,012", "@fanatelevision",
    ],
)
def test_prices_years_and_references_stay(text):
    assert clean_text(text) == text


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


def test_pictures_from_telegram_and_rss():
    from app.ingest.rss import parse_feed

    post = """<div class="tgme_widget_message" data-post="c/1">
      <a class="tgme_widget_message_photo_wrap"
         style="width:800px;background-image:url('https://cdn4.telesco.pe/file/x.jpg')"></a>
      <div class="tgme_widget_message_text">National Bank issues a new directive today</div>
    </div>"""
    assert parse_channel_html("t", "c", post, "en")[0].image == "https://cdn4.telesco.pe/file/x.jpg"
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
