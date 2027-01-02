"""Telegram transport simulation, with a real desk. No token or Telegram network calls."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.telegram import Bot, DESK


def scenario(desk, first_id=100):
    messages = []
    updates = []

    def mock(request):
        assert request.url.host == "api.telegram.org"
        body = json.loads(request.content)
        if request.url.path.endswith("/getUpdates"):
            result = list(updates)
            updates.clear()
        else:
            assert request.url.path.endswith("/sendMessage")
            assert body["chat_id"] == 42
            messages.append(body["text"])
            result = {"message_id": len(messages)}
        return httpx.Response(200, json={"ok": True, "result": result})

    class Local:
        def get(self, url):
            return desk.get(url.removeprefix(DESK))

        def post(self, url, **kw):
            if url.startswith(DESK + "/"):
                return desk.post(url.removeprefix(DESK), json=kw["json"])
            return wire.post(url, **kw)

    with TemporaryDirectory() as folder, httpx.Client(transport=httpx.MockTransport(mock)) as wire:
        path = Path(folder) / "state.json"
        def send(i, text, chat=42, kind="private"):
            updates.append({"update_id": first_id + i, "message": {"text": text, "from": {"id": chat},
                            "chat": {"id": chat, "type": kind}}})
            Bot(Local(), "1:fixture", 42, path).poll()  # Exercise restart on every update.

        send(0, "/start", chat=999)
        send(1, "/start", kind="group")
        assert not messages
        send(2, "/status")
        assert messages[-1] == "Belum ada tiket."
        send(3, "/tanya Bagaimana cara mengajukan cuti tahunan?")
        ticket = {"request_id": f"TG-1-{first_id+3}"}
        result = desk.get("/ticket/" + ticket["request_id"]).raise_for_status().json()
        assert result["source"] == "LV-01" and result["draft"]
        send(3, "/tanya Bagaimana cara mengajukan cuti tahunan?")
        assert len(messages) == 2
        send(4, "/status")
        assert "Menunggu" in messages[-1]
        desk.post("/reviewed", json=ticket).raise_for_status()
        send(5, "/status")
        assert all(result["draft"] not in m for m in messages)
        desk.post("/approve", json=ticket).raise_for_status()
        send(6, "/status")
        assert result["draft"] in messages[-1] and "LV-01" in messages[-1]
        send(7, "/tanya Ada selisih gaji bulan ini, bagaimana?")
        assert "antrean HR" in messages[-1] and "gaji" not in messages[-1]
        assert desk.post("/approve", json={"request_id": f"TG-1-{first_id+7}"}).status_code == 409
        send(8, "/status")
        assert "Menunggu" in messages[-1]
        assert "fixture" not in path.read_text()
        return messages


if __name__ == "__main__":
    import time
    with httpx.Client(base_url=DESK, trust_env=False, timeout=115) as client:
        result = scenario(client, int(time.time()))
        print("Telegram mock + desk passed", len(result), "outgoing responses")
