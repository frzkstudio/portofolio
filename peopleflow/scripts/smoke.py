"""Run against the live local stack. Does not publish or send replies."""
from pathlib import Path
import json
import os
import time
import uuid
import httpx

BASE = Path(__file__).parent
CASES = json.loads((BASE / "cases.json").read_text(encoding="utf-8"))


def run():
    prefix = uuid.uuid4().hex[:8]
    rows = []
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=115) as api:
        settings = api.get("/settings").raise_for_status().json()
        print(settings, flush=True)
        for i, (label, question, expected) in enumerate(CASES):
            body = dict(request_id=f"PF-{prefix}-{i+1:02}", question=question)
            start = time.perf_counter()
            result = api.post("/demo", json=body).raise_for_status().json()
            elapsed = round((time.perf_counter() - start)*1000)
            actual = result["source"] if result["queue"] == "draft" else result["reason"]
            print(label, expected, actual, elapsed, "ms", flush=True)
            rows.append(dict(label=label, question=question, expected=expected,
                             actual=actual, elapsed_ms=elapsed, **result))
            if i == 0:
                duplicate = api.post("/demo", json=body).raise_for_status().json()
                assert duplicate == result
                assert sum(r["request_id"] == body["request_id"] for r in api.get("/history").json()) == 1
        if target := os.getenv("REPORT_PATH"):
            Path(target).write_text(json.dumps(dict(settings=settings, cases=rows),
                                                ensure_ascii=False, indent=2), encoding="utf-8")
    assert all(row["actual"] == row["expected"] for row in rows)
    print(f"{len(rows)} routes and duplicate delivery passed")


if __name__ == "__main__":
    run()
