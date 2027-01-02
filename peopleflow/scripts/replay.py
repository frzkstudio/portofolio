"""Create a standalone offline viewer from a synthetic smoke-test report."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
report = json.loads((root / "docs/run.json").read_text(encoding="utf-8"))
data = json.dumps(report, ensure_ascii=False).replace("<", "\\u003c")
html = (root / "app/index.html").read_text(encoding="utf-8")
(root / "PeopleFlow-RAG-Demo.html").write_text(
    html.replace("const replay = null;", "const replay = " + data + ";"), encoding="utf-8")
