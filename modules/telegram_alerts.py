"""
Sends a Telegram message if TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID are set.
This is the "you don't need to babysit it, but you do get told when
something breaks" piece -- create a bot via @BotFather, message it once,
then get your chat id from https://api.telegram.org/bot<token>/getUpdates.
Safe no-op if not configured.
"""
import requests

from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID


def notify(message: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print(f"[notify - telegram not configured] {message}")
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            data={"chat_id": TELEGRAM_CHAT_ID, "text": message},
            timeout=15,
        )
    except Exception as e:  # noqa: BLE001
        print(f"[notify - telegram send failed] {e}")
