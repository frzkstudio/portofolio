"""Show a private chat ID locally after the operator sends a one-time pairing phrase."""
from getpass import getpass
import os
import secrets
import sys
import time
import httpx
from .telegram import Bot


def match(update, phrase):
    msg = update.get("message", {})
    sender = msg.get("from", {})
    chat = msg.get("chat", {})
    if (chat.get("type") == "private" and not sender.get("is_bot")
            and sender.get("id") == chat.get("id") and msg.get("text") == phrase):
        return chat.get("id")


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN") or getpass("Bot token (hidden): ").strip()
    with httpx.Client(trust_env=False) as client:
        # Reuse only the HTTP method. Pairing never calls sendMessage or persists chat IDs.
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as folder:
            bot = Bot(client, token, 1, Path(folder) / "unused")
            if bot.telegram("getWebhookInfo").get("url"):
                sys.exit("Use a dedicated bot without an active webhook.")
            phrase = "pair-" + secrets.token_hex(8)
            print("Send this private message to your new bot within 120 seconds:", phrase)
            until = time.monotonic() + 120
            offset = 0
            while time.monotonic() < until:
                for item in bot.telegram("getUpdates", allowed_updates=["message"], offset=offset, timeout=10):
                    offset = item["update_id"] + 1
                    if chat := match(item, phrase):
                        bot.telegram("getUpdates", offset=offset, timeout=0, limit=1)
                        print("Private chat ID:", chat)
                        return
            sys.exit("Pairing timed out.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        sys.exit("Check bot credentials, network and polling settings.")
