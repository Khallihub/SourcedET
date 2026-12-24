"""Who is calling: a verified Telegram user, or an admin."""

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException

from app.api.telegram_auth import InvalidInitData, validate_init_data
from app.config import get_settings

DEV_USER = {"id": 1, "first_name": "Dev"}
MIN_ADMIN_SECRET = 16


def telegram_user(x_telegram_init_data: Annotated[str, Header()] = "") -> dict:
    """The user from signed initData. Anything missing, forged or expired is a 401."""
    s = get_settings()
    if not x_telegram_init_data and s.allow_dev_auth:
        return DEV_USER
    try:
        return validate_init_data(x_telegram_init_data, s.telegram_bot_token)["user"]
    except InvalidInitData as exc:
        raise HTTPException(401, "Open this app from Telegram") from exc


def admin(x_admin_secret: Annotated[str, Header()] = "") -> None:
    secret = get_settings().admin_secret
    if len(secret) < MIN_ADMIN_SECRET:
        raise HTTPException(403, "The admin panel is off: set ADMIN_SECRET (16+ characters)")
    if not hmac.compare_digest(secret.encode(), x_admin_secret.encode()):
        raise HTTPException(403, "Wrong admin secret")


TelegramUser = Annotated[dict, Depends(telegram_user)]
