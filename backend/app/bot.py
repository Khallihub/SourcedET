"""Minimal Telegram bot: /start replies with a button that opens the Mini App.

Long-polling, no extra dependency. Run: python -m app.bot
Also do once in @BotFather: /newbot, then /setmenubutton (or /newapp) pointing at MINIAPP_URL.
"""

import logging
import time

import httpx

from app.config import get_settings

log = logging.getLogger("zena.bot")

WELCOME = (
    "ሰላም! 👋 Zena brings Ethiopian business news from many outlets into one place — "
    "each story once, with all its sources.\n\n"
    "Tap the button to open today's stories."
)


def main() -> None:
    s = get_settings()
    if not s.telegram_bot_token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in backend/.env")
    api = f"https://api.telegram.org/bot{s.telegram_bot_token}"
    offset = 0
    with httpx.Client(timeout=40) as client:
        log.info("bot polling…")
        while True:
            try:
                resp = client.get(f"{api}/getUpdates", params={"timeout": 30, "offset": offset})
                for upd in resp.json().get("result", []):
                    offset = upd["update_id"] + 1
                    msg = upd.get("message") or {}
                    if msg.get("text", "").startswith("/start"):
                        client.post(
                            f"{api}/sendMessage",
                            json={
                                "chat_id": msg["chat"]["id"],
                                "text": WELCOME,
                                "reply_markup": {
                                    "inline_keyboard": [
                                        [{"text": "📰 Open Zena", "web_app": {"url": s.miniapp_url}}]
                                    ]
                                },
                            },
                        )
            except httpx.HTTPError as exc:
                log.warning("polling error: %s", exc)
                time.sleep(3)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
