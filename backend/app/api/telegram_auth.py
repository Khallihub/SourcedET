"""Validate Telegram Mini App initData (https://core.telegram.org/bots/webapps).

The Mini App sends window.Telegram.WebApp.initData in the X-Telegram-Init-Data header.
We verify its HMAC with the bot token, so we know the user without any sign-up form.
"""

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

MAX_AGE_SECONDS = 24 * 3600
MAX_CLOCK_SKEW = 300  # a date further ahead than this is not a real sign-in


class InvalidInitData(Exception):
    pass


def validate_init_data(init_data: str, bot_token: str, max_age: int = MAX_AGE_SECONDS) -> dict:
    if not init_data or not bot_token:
        raise InvalidInitData("missing initData or bot token")
    pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received_hash = pairs.pop("hash", None)
    if not received_hash:
        raise InvalidInitData("no hash")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received_hash):
        raise InvalidInitData("bad hash")

    try:
        auth_date = int(pairs["auth_date"])
        user = json.loads(pairs["user"])
        int(user["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidInitData("no user or date") from exc
    if not -MAX_CLOCK_SKEW <= time.time() - auth_date <= max_age:
        raise InvalidInitData("initData expired")
    return {"user": user, "auth_date": auth_date}
