"""Opt-in Telegram long polling for ONE private demonstration chat.

Run separately with python -m app.telegram. The token stays outside the desk.
"""
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sys
import time

import httpx

STATE = Path(__file__).resolve().parents[1] / ".demo" / "bot-state.json"
DESK = "http://127.0.0.1:8000"
HELP = ("PeopleFlow · demo HR. Gunakan data fiktif saja.\n"
        "/tanya Bagaimana cara mengajukan cuti tahunan?\n"
        "/status untuk mengecek tiket terakhir. Draf menunggu persetujuan di meja HR.")


class Bot:
    def __init__(self, client, token, chat_id, state=STATE):
        if not re.fullmatch(r"[1-9][0-9]*", str(chat_id)):
            raise ValueError("Expected one positive private chat ID")
        if not re.fullmatch(r"[0-9]+:[a-zA-Z0-9_-]+", token):
            raise ValueError("Invalid bot token format")
        self.client = client
        self.chat_id = int(chat_id)
        self.url = "https://api.telegram.org/bot" + token + "/"
        self.state = state
        self.data = {"owner": [token.split(":")[0], self.chat_id], "offset": 0, "latest": None}
        if state.exists():
            saved = json.loads(state.read_text())
            if saved["owner"] != self.data["owner"]:
                raise ValueError("Use a fresh .demo/bot-state.json for a different chat or bot")
            self.data = saved

    def telegram(self, method, **params):
        response = self.client.post(self.url + method, json=params, timeout=40)
        if response.status_code == 429:
            wait = int(response.json().get("parameters", {}).get("retry_after", 5))
            time.sleep(max(1, wait))
        if not response.is_success or response.json().get("ok") is not True:
            raise RuntimeError("Telegram request failed")
        return response.json()["result"]

    def reply(self, text, update_id):
        if text in ("/start", "/help"):
            return HELP
        if text == "/status":
            ticket = self.data["latest"]
            if not ticket:
                return "Belum ada tiket."
            result = self.client.get(DESK + "/ticket/" + ticket).raise_for_status().json()
            if result["approved"] and result["queue"] == "draft":
                return f"{ticket} · Disetujui HR · {result['source']}\n{result['draft']}"
            return ticket + (" · Sudah ditinjau HR." if result["reviewed"] else " · Menunggu tinjauan HR.")
        if not text.startswith("/tanya "):
            return HELP
        q = text[7:].strip()
        if not 5 <= len(q) <= 400:
            return "Masukkan pertanyaan fiktif sepanjang 5–400 karakter."
        ticket = f"TG-{self.data['owner'][0]}-{update_id}"
        result = self.client.post(DESK + "/demo", json={"request_id": ticket, "question": q},
                                  timeout=115).raise_for_status().json()
        if result["request_id"] != ticket:
            raise ValueError("Ticket mismatch")
        self.data["latest"] = ticket
        label = "Draf menunggu persetujuan HR." if result["queue"] == "draft" else "Masuk antrean HR."
        return f"{ticket} · {label} Gunakan /status untuk mengecek."

    def poll(self):
        updates = self.telegram("getUpdates", offset=self.data["offset"], timeout=25,
                                limit=5, allowed_updates=["message"])
        for u in updates:
            uid = u["update_id"]
            if uid < self.data["offset"]:
                continue
            msg = u.get("message", {})
            chat = msg.get("chat", {})
            sender = msg.get("from", {})
            if (chat.get("type") == "private" and chat.get("id") == self.chat_id
                    and sender.get("id") == self.chat_id and not sender.get("is_bot")
                    and isinstance(msg.get("text"), str)):
                reply = self.reply(msg["text"].strip(), uid)
                self.telegram("sendMessage", chat_id=self.chat_id, text=reply)
            self.data["offset"] = uid + 1
            self.state.parent.mkdir(exist_ok=True)
            tmp = self.state.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data))
            tmp.replace(self.state)


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN") or getpass("Bot token (hidden): ").strip()
    chat = os.getenv("TELEGRAM_CHAT_ID") or input("Allowed private chat ID: ").strip()
    with httpx.Client(trust_env=False, timeout=15) as client:
        client.get(DESK + "/settings").raise_for_status()
        bot = Bot(client, token, chat)
        if bot.telegram("getWebhookInfo").get("url"):
            sys.exit("Use a dedicated bot without an active Telegram webhook.")
        print("Private bot active. Press Ctrl+C to stop.")
        while True:
            try:
                bot.poll()
            except (httpx.HTTPError, RuntimeError, ValueError, KeyError):
                print("Check the local desk and Telegram connection. Retrying in 5 seconds.")
                time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        # Never print request exceptions containing the bot URL.
        sys.exit("Cannot start. Check the desk, bot credentials, chat ID and .demo/bot-state.json.")
