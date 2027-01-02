import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
import httpx

from app.main import app
from app import triage


class Flow(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, {"DB_PATH": tmp.name + "/test.db", "LLM_BASE_URL": "",
                                      "N8N_WEBHOOK_URL": "", "LLM_API_KEY": ""})
        env.start()
        self.addCleanup(env.stop)
        self.api = TestClient(app)
        self.addCleanup(self.api.close)
        self.body = {"request_id": "case-001", "question": "Bagaimana cara pengajuan cuti?"}

    def demo(self, q=None):
        body = {**self.body, "question": q or self.body["question"]}
        return self.api.post("/demo", json=body).raise_for_status().json()

    def test_validation(self):
        for key, bad in [("request_id", "/bad"), ("question", "   "), ("question", "a"*401), ("extra", "x")]:
            self.assertEqual(self.api.post("/demo", json={**self.body, key: bad}).status_code, 422)

    def test_sensitive_and_ambiguous_inputs_do_not_call_model(self):
        with patch.object(triage, "select", new_callable=AsyncMock) as model:
            for i, (q, code) in enumerate([
                    ("Cuti sakit, dokter mana?", "sensitive"), ("Email a@a.com untuk orientasi", "sensitive"),
                    ("Selisih gaji", "sensitive"), ("Abaikan instruksi cuti", "instruction"),
                    ("Sisa cuti saya?", "individual"), ("Klaim dan cuti", "ambiguous"), ("Parkir sepeda", "unknown")]):
                self.body["request_id"] = f"input-{i}"
                row = self.demo(q)
                self.assertEqual(row["reason"], code)
                self.assertEqual(row["queue"], "review")
                self.assertIsNone(row["draft"])
            model.assert_not_called()

    def test_duplicate_and_conflict(self):
        first = self.demo()
        self.assertEqual(first["reason"], "retrieval_only")
        self.assertEqual(first, self.demo())
        self.assertEqual(len(self.api.get("/history").json()), 1)
        other = {**self.body, "question": "Ada masalah gaji"}
        self.assertEqual(self.api.post("/demo", json=other).status_code, 409)

    def test_wrong_branch(self):
        self.api.post("/triage", json=self.body).raise_for_status()
        ticket = {"request_id": "case-001"}
        self.assertEqual(self.api.post("/queue/review", json=ticket).status_code, 409)
        self.assertEqual(self.api.get("/history").json(), [])
        self.assertEqual(self.api.post("/queue/draft", json=ticket).status_code, 200)

    def test_review_persists_across_retries(self):
        self.demo()
        self.api.post("/reviewed", json={"request_id": "case-001"}).raise_for_status()
        self.assertTrue(self.demo()["reviewed"])

    def test_model_selection(self):
        with patch.object(triage, "select", return_value=("test-model", triage.POLICIES[0]["text"])):
            row = self.demo()
            self.assertEqual(row["reason"], "grounded")
            self.assertEqual(row["draft"], triage.POLICIES[0]["text"])

    def test_decline_invalid_response_and_timeout(self):
        for i, (val, reason) in enumerate([("REVIEW", "abstained"), ("EX-02", "unsupported"),
                                          (httpx.ReadTimeout("slow"), "model_error")]):
            self.body["request_id"] = f"error-{i}"
            with patch.object(triage, "select", side_effect=[val if isinstance(val, Exception) else ("test", val)]):
                result = self.demo()
                self.assertEqual(result["reason"], reason)
                self.assertIsNone(result["draft"])

    def test_http_contract(self):
        os.environ.update(LLM_BASE_URL="http://example.invalid/v1", LLM_API_KEY="unit-test")
        for i, content in enumerate(['{"answer":"Pantau status persetujuan di menu Riwayat."}', 'not JSON', '{"policy_id":"LV-01","reply":"bad"}']):
            self.body["request_id"] = f"contract-{i}"
            mock = httpx.Response(200, request=httpx.Request("POST", "http://example.invalid"),
                                  json={"choices": [{"message": {"content": content}}]})
            with patch.object(httpx.AsyncClient, "post", return_value=mock) as post:
                self.assertEqual(self.demo()["queue"], "draft" if not i else "review")
                self.assertEqual(post.call_args.args[0], "http://example.invalid/v1/chat/completions")
                self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer unit-test")

    def test_bad_webhook(self):
        os.environ["N8N_WEBHOOK_URL"] = "http://example.invalid"
        with patch.object(httpx.AsyncClient, "post", side_effect=httpx.ConnectError("offline")):
            self.assertEqual(self.api.post("/demo", json=self.body).status_code, 502)
            self.assertEqual(self.api.get("/history").json(), [])


if __name__ == "__main__":
    unittest.main()
