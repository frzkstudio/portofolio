"""PeopleFlow. Local portfolio sandbox for fictional questions only."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import triage

app = FastAPI(title="PeopleFlow", version="2.0.0")
ROOT = Path(__file__).parent


@contextmanager
def db():
    cx = sqlite3.connect(os.getenv("DB_PATH", "peopleflow.db"), timeout=5)
    try:
        with cx:
            cx.execute("""CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY, question TEXT NOT NULL, result TEXT NOT NULL,
                done INTEGER DEFAULT 0, reviewed INTEGER DEFAULT 0)""")
            yield cx
    finally:
        cx.close()


def existing(req):
    with db() as cx:
        row = cx.execute("SELECT question, result FROM runs WHERE id=?", (req.request_id,)).fetchone()
    if row and row[0] != req.question:
        raise HTTPException(409, "Request ID was already used for a different question")
    return json.loads(row[1]) if row else None


class Ticket(BaseModel):
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{3,60}$")


@app.post("/triage")
async def analyze(req: triage.Request):
    if found := existing(req):
        return found
    result = dict(request_id=req.request_id, **await triage.route(req.question),
                  created=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    # Only the first result wins. Concurrent retries may still invoke inference twice.
    with db() as cx:
        cx.execute("INSERT OR IGNORE INTO runs(id,question,result) VALUES (?,?,?)",
                   (req.request_id, req.question, json.dumps(result)))
    return existing(req)


@app.post("/queue/{queue}")
def enqueue(queue: Literal["draft", "review"], ticket: Ticket):
    with db() as cx:
        row = cx.execute("SELECT result, reviewed FROM runs WHERE id=?", (ticket.request_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Unknown ticket")
        result = json.loads(row[0])
        if result["queue"] != queue:
            raise HTTPException(409, "Incorrect queue")
        cx.execute("UPDATE runs SET done=1 WHERE id=?", (ticket.request_id,))
    return {**result, "reviewed": bool(row[1])}


@app.post("/reviewed")
def mark_reviewed(ticket: Ticket):
    with db() as cx:
        if not cx.execute("UPDATE runs SET reviewed=max(reviewed,1) WHERE id=? AND done=1",
                          (ticket.request_id,)).rowcount:
            raise HTTPException(404, "Unknown ticket")
    return {"reviewed": True}


@app.get("/history")
def history():
    with db() as cx:
        rows = cx.execute("SELECT question,result,reviewed FROM runs WHERE done=1 ORDER BY rowid DESC LIMIT 30")
        return [dict(question=q, **json.loads(r), reviewed=bool(a), approved=a == 2) for q, r, a in rows]


@app.post("/demo")
async def demo(req: triage.Request):
    hook = os.getenv("N8N_WEBHOOK_URL")
    if not hook:
        result = await analyze(req)
        return enqueue(result["queue"], Ticket(request_id=req.request_id))
    existing(req)
    try:
        async with httpx.AsyncClient(timeout=105, trust_env=False) as client:
            res = await client.post(hook, json=req.model_dump())
            res.raise_for_status()
            result = res.json()
            if not isinstance(result, dict) or result.get("request_id") != req.request_id or "reviewed" not in result:
                raise ValueError()
            return result
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "Periksa n8n dan pastikan workflow sudah dipublikasikan.") from None


@app.get("/settings")
def settings():
    url, model = triage.config()
    return {"engine": "n8n" if os.getenv("N8N_WEBHOOK_URL") else "Direct",
            "model": model if url else "offline", "retrieval": "E5 + sqlite-vec"}


@app.get("/")
def index():
    return FileResponse(ROOT / "index.html")


@app.get("/examples")
def examples():
    path = ROOT.parent / "scripts" / "cases.json"
    return [item[:2] for item in json.loads(path.read_text(encoding="utf-8"))]


@app.get("/ticket/{request_id}")
def lookup(request_id: str):
    with db() as cx:
        row = cx.execute("SELECT result, reviewed FROM runs WHERE id=? AND done=1", (request_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Ticket not found")
        return {**json.loads(row[0]), "reviewed": bool(row[1]), "approved": row[1] == 2}


@app.post("/approve")
def approve(ticket: Ticket):
    if not ticket.request_id.startswith("TG-") or lookup(ticket.request_id)["queue"] != "draft":
        raise HTTPException(409, "Only a Telegram draft can be released")
    with db() as cx:
        cx.execute("UPDATE runs SET reviewed=2 WHERE id=? AND done=1", (ticket.request_id,))
    return lookup(ticket.request_id)
