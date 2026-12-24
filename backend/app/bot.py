"""Minimal Telegram bot: /start replies with a button that opens the Mini App.

Long-polling, no extra dependency. Run: python -m app.bot
It also sets the button beside the message box, so nothing is needed in @BotFather after /newbot.
For links that open a story, set the Main Mini App there (Bot Settings > Configure Mini App).
"""

import logging
import time

import httpx

from app.config import get_settings

log = logging.getLogger("zena.bot")

WELCOME = (
    "ሰላም! 👋 ZenaPulse brings Ethiopian news from many outlets into one place — "
    "each story once, with all its sources.\n\n"
    "Tap the button to open today's stories."
)


def main() -> None:
    s = get_settings()
    if not s.telegram_bot_token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN in backend/.env")
    api = f"https://api.telegram.org/bot{s.telegram_bot_token}"
    open_button = {"text": "📰 Open ZenaPulse", "web_app": {"url": s.miniapp_url}}
    offset = 0
    with httpx.Client(timeout=40) as client:
        menu = {"type": "web_app", "text": "ዜና", "web_app": {"url": s.miniapp_url}}
        try:
            client.post(f"{api}/setChatMenuButton", json={"menu_button": menu}).raise_for_status()
        except httpx.HTTPError as exc:
            log.warning("menu button not set: %s", type(exc).__name__)  # its text holds the token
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
                                "reply_markup": {"inline_keyboard": [[open_button]]},
                            },
                        )
            except httpx.HTTPError as exc:
                log.warning("polling error: %s", type(exc).__name__)
                time.sleep(3)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its URLs contain the bot token
    main()
