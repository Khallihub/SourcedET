"""Paying for Premium with Chapa (its v2 API, docs.chapa.global), whose checkout
page offers Telebirr and other ways to pay.

Chapa's webhook and the reader's browser only tell us "look at this payment again". Whether it was
paid, and how much, always comes from Chapa's own verify address, asked with our key. So a made-up
message can never give anyone Premium.

Off without CHAPA_SECRET_KEY or while the price is 0. A live key also needs CHAPA_LIVE=true:
Telegram wants digital services inside Mini Apps to be sold for Telegram Stars, so taking real money
here has to be a decision, not an accident.
"""

import logging
import secrets
from decimal import Decimal, InvalidOperation
from typing import Literal

import httpx

from app import runtime
from app.config import get_settings
from app.db import session

log = logging.getLogger("zena.payments")
API = "https://api.chapa.global/v2/payments"  # the same for test and live: the key decides
DAYS = 30
MAX_OPEN_PER_DAY = 10  # checkouts one reader may start


class PaymentError(Exception):
    """Chapa could not be reached, or answered something we do not accept."""


def http_client() -> httpx.Client:
    headers = {"Authorization": f"Bearer {get_settings().chapa_secret_key}"}
    return httpx.Client(timeout=15, headers=headers)


def _test_key() -> bool:
    return get_settings().chapa_secret_key.startswith("CHAPA_TEST_")


def mode() -> Literal["off", "test", "live"]:
    s = get_settings()
    if not s.chapa_secret_key or runtime.load().plus_price_birr <= 0:
        return "off"
    if _test_key():
        return "test"
    return "live" if s.chapa_live else "off"


def _call(method: str, path: str, **kwargs) -> tuple[int, dict]:
    try:
        with http_client() as client:
            resp = client.request(method, f"{API}/{path}", **kwargs)
            body = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise PaymentError(f"Chapa did not answer properly: {type(exc).__name__}") from exc
    if resp.status_code in (401, 403, 429) or resp.status_code >= 500:
        raise PaymentError(f"Chapa answered {resp.status_code}")
    return resp.status_code, body if isinstance(body, dict) else {}


def checkout(user_id: int) -> str:
    """Start a payment and return the address of Chapa's page. The server sets the price."""
    amount = runtime.load().plus_price_birr
    tx_ref = f"zp{secrets.token_hex(9)}"  # Chapa takes 20 characters at most
    with session() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(724004, hashint8(%s))", (user_id,))
        started = conn.execute(
            """SELECT count(*) AS n FROM payments
               WHERE telegram_user_id=%s AND created_at > now() - interval '1 day'""",
            (user_id,),
        ).fetchone()["n"]
        if started >= MAX_OPEN_PER_DAY:
            raise OverflowError
        # Stored first: a payment must never exist at Chapa without a row here.
        conn.execute(
            """INSERT INTO payments (tx_ref, telegram_user_id, amount_birr, days, test)
               VALUES (%s, %s, %s, %s, %s)""",
            (tx_ref, user_id, amount, DAYS, _test_key()),
        )
    site = get_settings().miniapp_url.rstrip("/")
    status, body = _call("POST", "hosted", headers={"Idempotency-Key": tx_ref}, json={
        "amount": amount * 100,  # in cents
        "currency": "ETB",
        "merchant_reference": tx_ref,
        "return_url": f"{site}/paid",
        "customization": {"title": "Zena Plus", "description": f"Premium for {DAYS} days"},
    })  # no name, email or phone: Chapa asks the payer for what it needs
    data = body.get("data")
    url = data.get("checkout_url") if isinstance(data, dict) else None
    if status != 200 or not str(url or "").startswith("https://"):
        log.warning("Chapa refused a checkout: %s %s", status, str(body.get("message"))[:300])
        _fail(tx_ref)
        raise PaymentError("Chapa refused the checkout")
    return url


def _fail(tx_ref: str) -> None:
    with session() as conn:
        conn.execute(
            "UPDATE payments SET status='failed' WHERE tx_ref=%s AND status='pending'", (tx_ref,)
        )


def confirm(tx_ref: str) -> None:
    """Ask Chapa about one of our payments, and give Premium once if it was really paid."""
    with session() as conn:
        ours = conn.execute(
            "SELECT * FROM payments WHERE tx_ref=%s AND status<>'paid'", (tx_ref,)
        ).fetchone()
    if not ours:
        return  # not ours, or already handled: Chapa may send the same message many times
    if ours["test"] != _test_key():
        return  # started with the other kind of key; a test payment never counts as a live one
    status, body = _call("GET", f"{ours['tx_ref']}/verify")
    data = body.get("data")
    if status != 200 or not isinstance(data, dict):
        return  # nobody has paid yet
    if data.get("status") in ("FAILED", "CANCELLED"):
        return _fail(tx_ref)
    if data.get("status") != "SUCCESS":
        return
    try:
        amount = Decimal(str(data.get("amount")))
    except InvalidOperation:
        amount = None
    if amount is not None and not amount.is_finite():
        amount = None
    if (
        data.get("merchant_reference") != ours["tx_ref"]
        or data.get("currency") != "ETB"
        or amount is None
        or amount < ours["amount_birr"] * 100  # Chapa adds its fee to what the reader pays
    ):
        log.error("Payment %s does not match what we asked for. Premium not given.", ours["tx_ref"])
        return
    with session() as conn:
        paid = conn.execute(
            """UPDATE payments SET status='paid', paid_at=now(), chapa_ref=%s
               WHERE tx_ref=%s AND status<>'paid' RETURNING telegram_user_id, days""",
            (str(data.get("chapa_reference") or "")[:100], tx_ref),
        ).fetchone()
        if paid:  # only one of several messages at once gets here
            conn.execute(
                """UPDATE users SET plus_requested_at=NULL, plan='plus', plan_until=
                       CASE WHEN plan='plus' AND plan_until IS NULL THEN NULL
                            WHEN plan='plus' THEN greatest(plan_until, now())
                            ELSE now() END + make_interval(days => %s)
                   WHERE telegram_user_id=%s""",
                (paid["days"], paid["telegram_user_id"]),
            )


def confirm_open(user_id: int) -> None:
    """Look again at this reader's own recent payments, in case Chapa's message never came."""
    with session() as conn:
        rows = conn.execute(
            """SELECT tx_ref FROM payments WHERE telegram_user_id=%s AND status='pending'
               AND created_at > now() - interval '3 days' ORDER BY created_at DESC LIMIT 3""",
            (user_id,),
        ).fetchall()
    for row in rows:
        confirm(row["tx_ref"])


def latest() -> list[dict]:
    with session() as conn:
        return conn.execute(
            """SELECT p.tx_ref, p.amount_birr, p.status, p.test, p.created_at, p.paid_at,
                      p.telegram_user_id, concat_ws(' ', nullif(u.first_name, ''),
                      nullif(u.last_name, '')) AS name
               FROM payments p LEFT JOIN users u USING (telegram_user_id)
               ORDER BY p.created_at DESC LIMIT 50"""
        ).fetchall()
