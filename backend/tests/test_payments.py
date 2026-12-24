import json

import httpx
import pytest

from app import payments, runtime, users
from app.config import get_settings
from tests.test_users import ADMIN, V1, abebe  # noqa: F401 - a fixture


class FakeChapa:
    """Answers as Chapa does. `paid` is what its verify address says about every payment."""

    def __init__(self):
        self.started, self.verified, self.paid, self.down = [], 0, None, False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == f"Bearer {get_settings().chapa_secret_key}"
        if self.down:
            raise httpx.ConnectError("down")
        if request.url.path.endswith("/hosted"):
            self.started.append(json.loads(request.content))
            assert request.headers["Idempotency-Key"] == self.started[-1]["merchant_reference"]
            return httpx.Response(200, json={
                "status": "success", "data": {"checkout_url": "https://checkout.chapa.global/x"}})
        self.verified += 1
        if self.paid is None:
            return httpx.Response(404, json={"status": "failed", "data": None})
        ref = request.url.path.split("/")[-2]
        return httpx.Response(200, json={"status": "success", "data": {
            "status": "SUCCESS", "amount": 20398, "service_fee": 498, "currency": "ETB",
            "merchant_reference": ref, "chapa_reference": "AB12", **self.paid}})


@pytest.fixture
def chapa(abebe, monkeypatch):  # noqa: F811
    fake = FakeChapa()
    monkeypatch.setattr(get_settings(), "chapa_secret_key", "CHAPA_TEST_PRIV_abc")
    monkeypatch.setattr(payments, "http_client", lambda: httpx.Client(
        transport=httpx.MockTransport(fake),
        headers={"Authorization": f"Bearer {get_settings().chapa_secret_key}"}))
    runtime.save(runtime.RuntimeSettings(plus_price_birr=199))
    return fake


def pay(client) -> str:
    assert client.post(f"{V1}/me/plus/checkout").json() == {
        "checkout_url": "https://checkout.chapa.global/x"}
    with payments.session() as conn:
        return conn.execute(
            "SELECT tx_ref FROM payments ORDER BY created_at DESC").fetchone()["tx_ref"]


def days_left(db) -> int:
    with db() as conn:
        return conn.execute(
            "SELECT round(extract(epoch FROM plan_until - now()) / 86400)::int AS d FROM users"
        ).fetchone()["d"]


def test_paying_gives_plus_once_however_often_chapa_tells_us(abebe, chapa, db):  # noqa: F811
    ref = pay(abebe)
    sent = chapa.started[0]
    assert (sent["amount"], sent["currency"], sent["merchant_reference"]) == (19900, "ETB", ref)
    assert len(ref) <= 20  # Chapa refuses longer ones
    assert not {"customer", "email", "phone_number"} & sent.keys()
    assert abebe.post(f"{V1}/me/plus/check").json()["plan"] == "free"  # opened, not paid
    chapa.paid = {}
    for _ in range(2):
        sent = abebe.post(f"{V1}/payments/chapa", json={"merchant_reference": ref})
        assert sent.status_code == 200
    assert abebe.get(f"{V1}/me").json()["plan"] == "plus"
    assert days_left(db) == 30
    assert abebe.post(f"{V1}/me/plus/checkout").status_code == 409
    row = abebe.get(f"{V1}/admin/payments", headers=ADMIN).json()[0]
    assert (row["status"], row["test"], row["name"]) == ("paid", True, "Abebe")


def test_the_app_can_check_by_itself_when_no_message_came(abebe, chapa):  # noqa: F811
    pay(abebe)
    chapa.paid = {}
    assert abebe.post(f"{V1}/me/plus/check").json()["plan"] == "plus"


@pytest.mark.parametrize("wrong", [
    {"amount": 199}, {"amount": 19899}, {"amount": "NaN"}, {"amount": None}, {"currency": "USD"},
    {"merchant_reference": "other"},
    {"status": "PENDING"}, {"status": "FAILED"}, {"status": "CANCELLED"}, {"status": "INCOMPLETE"}])
def test_a_payment_that_does_not_match_gives_nothing(abebe, chapa, wrong):  # noqa: F811
    ref = pay(abebe)
    chapa.paid = wrong
    abebe.post(f"{V1}/payments/chapa", json={"merchant_reference": ref, "status": "success"})
    assert abebe.get(f"{V1}/me").json()["plan"] == "free"


def test_a_price_without_the_fee_on_top_counts_too(abebe, chapa):  # noqa: F811
    ref = pay(abebe)
    chapa.paid = {"amount": 19900}
    payments.confirm(ref)
    assert abebe.get(f"{V1}/me").json()["plan"] == "plus"


def test_a_made_up_message_does_not_even_reach_chapa(abebe, chapa):  # noqa: F811
    chapa.paid = {}
    guess = {"merchant_reference": "zpguess", "status": "success"}
    for body in (guess, {"merchant_reference": ["x"]}, {}):
        assert abebe.post(f"{V1}/payments/chapa", json=body).status_code == 200
    assert chapa.verified == 0
    assert abebe.get(f"{V1}/me").json()["plan"] == "free"


def test_chapa_down_is_reported_and_tried_again(abebe, chapa):  # noqa: F811
    ref = pay(abebe)
    chapa.down = True
    assert abebe.post(f"{V1}/me/plus/checkout").status_code == 502
    assert abebe.post(f"{V1}/payments/chapa", json={"merchant_reference": ref}).status_code == 503
    chapa.down, chapa.paid = False, {}
    assert abebe.post(f"{V1}/payments/chapa", json={"merchant_reference": ref}).status_code == 200
    assert abebe.get(f"{V1}/me").json()["plan"] == "plus"


def test_two_open_payments_add_up_and_an_endless_plan_stays_endless(abebe, chapa, db):  # noqa: F811
    first, second = pay(abebe), pay(abebe)
    chapa.paid = {}
    payments.confirm(first)
    payments.confirm(second)
    assert days_left(db) == 60
    users.set_plan(42, "free", None)
    third = pay(abebe)
    users.set_plan(42, "plus", None)
    payments.confirm(third)
    assert abebe.get(f"{V1}/me").json()["plan_until"] is None


def test_off_without_a_key_a_price_or_a_decision_to_go_live(abebe, chapa, monkeypatch):  # noqa: F811
    def shown():
        return abebe.get(f"{V1}/config").json()["plus_payment"]

    assert shown() == "test"
    runtime.save(runtime.RuntimeSettings(plus_price_birr=0))
    assert shown() == "off"
    runtime.save(runtime.RuntimeSettings(plus_price_birr=199))
    monkeypatch.setattr(get_settings(), "chapa_secret_key", "CHAPA_LIVE_PRIV_real")
    assert shown() == "off"
    assert abebe.post(f"{V1}/me/plus/checkout").status_code == 404
    monkeypatch.setattr(get_settings(), "chapa_live", True)
    assert shown() == "live"


def test_a_test_payment_never_counts_once_the_key_is_live(abebe, chapa, monkeypatch):  # noqa: F811
    ref = pay(abebe)
    chapa.paid = {}
    monkeypatch.setattr(get_settings(), "chapa_secret_key", "CHAPA_LIVE_PRIV_real")
    payments.confirm(ref)
    assert chapa.verified == 0
    assert abebe.get(f"{V1}/me").json()["plan"] == "free"


def test_limits_blocks_and_deleting_the_profile(abebe, chapa, db):  # noqa: F811
    ref = pay(abebe)
    for _ in range(payments.MAX_OPEN_PER_DAY - 1):
        pay(abebe)
    assert abebe.post(f"{V1}/me/plus/checkout").status_code == 429
    users.set_blocked(42, True)
    assert abebe.post(f"{V1}/me/plus/checkout").status_code == 403
    users.set_blocked(42, False)
    abebe.delete(f"{V1}/me")
    chapa.paid = {}
    payments.confirm(ref)  # paid after deleting: recorded, without a name
    row = [p for p in payments.latest() if p["status"] == "paid"]
    assert [(p["telegram_user_id"], p["name"]) for p in row] == [(None, "")]


def test_paying_needs_a_verified_user(client):
    for path in ("checkout", "check"):
        assert client.post(f"{V1}/me/plus/{path}").status_code == 401
