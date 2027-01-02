from tempfile import TemporaryDirectory
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app
from app import triage
from app.telegram import Bot
from app.pair import match
from scripts.telegram_check import scenario


class RagAndTelegram(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, DB_PATH=tmp.name + "/demo.db", LLM_BASE_URL="", N8N_WEBHOOK_URL="")
        env.start()
        self.addCleanup(env.stop)
        self.api = TestClient(app)
        self.addCleanup(self.api.close)

    def test_telegram_conversation(self):
        self.assertEqual(len(scenario(self.api)), 7)

    def test_private_pairing(self):
        msg = {"chat": {"type": "private", "id": 42}, "from": {"id": 42}, "text": "code"}
        self.assertEqual(match({"message": msg}, "code"), 42)
        self.assertIsNone(match({"message": msg}, "wrong"))
        msg["chat"]["type"] = "group"
        self.assertIsNone(match({"message": msg}, "code"))

    def test_chat_allowlist(self):
        for bad in ["", "-20", "0", "123,55"]:
            with self.assertRaises(ValueError):
                Bot(None, "1:fixture", bad)

    def test_semantic_match_no_exact_term(self):
        q = "Bagaimana cara meminta izin kerja remote?"
        hits = triage.index().search(q)
        self.assertEqual(hits[0][0]["id"], "WF-06")
        self.assertTrue(all(term not in q.lower() for term in hits[0][0]["terms"]))
        self.assertGreater(hits[0][1], hits[1][1])

    def test_privacy_before_embedding(self):
        with patch.object(triage, "index") as encoder:
            r = self.api.post("/demo", json={"question": "Periksa gaji saya", "request_id": "private"})
            self.assertEqual(r.json()["hits"], [])
            encoder.assert_not_called()

    def test_near_tie(self):
        with patch.object(triage, "index") as encoder:
            encoder.return_value.search.return_value = [(triage.POLICIES[0], .9), (triage.POLICIES[1], .895)]
            r = self.api.post("/demo", json={"question": "Minta informasi", "request_id": "tie"})
            self.assertEqual(r.json()["reason"], "ambiguous")

    def test_unsupported_claim(self):
        with patch.object(triage, "select", return_value=("fake", "Cuti sudah disetujui.")):
            r = self.api.post("/demo", json={"question": "Bagaimana cara mengajukan cuti tahunan?", "request_id": "test"})
            self.assertIsNone(r.json()["draft"])
            self.assertEqual(r.json()["reason"], "unsupported")
