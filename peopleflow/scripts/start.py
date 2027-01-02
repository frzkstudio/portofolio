"""Run a local, isolated n8n instance and the FastAPI desk on the same host."""
import os
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ.pop("TELEGRAM_CHAT_ID", None)
from pathlib import Path
import shutil
import subprocess
import sys
import time
from contextlib import ExitStack
import httpx

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
HOME = ROOT / ".demo"
HOME.mkdir(exist_ok=True)
NODE = shutil.which("node")
N8N = Path(os.getenv("N8N_BIN", ROOT / "node_modules/n8n/bin/n8n"))
if not NODE or not N8N.is_file():
    sys.exit("Install Node.js and n8n first. See README.md.")
ENV = dict(os.environ, N8N_USER_FOLDER=str(HOME), N8N_LISTEN_ADDRESS="127.0.0.1",
           N8N_HOST="127.0.0.1", N8N_PORT="5678", N8N_PROTOCOL="http",
           N8N_DIAGNOSTICS_ENABLED="false", N8N_VERSION_NOTIFICATIONS_ENABLED="false",
           N8N_TEMPLATES_ENABLED="false", N8N_PERSONALIZATION_ENABLED="false",
           N8N_COMMUNITY_PACKAGES_ENABLED="false", N8N_SECURE_COOKIE="false",
           EXECUTIONS_DATA_SAVE_ON_SUCCESS="none", EXECUTIONS_DATA_SAVE_ON_ERROR="none",
           NO_PROXY="localhost,127.0.0.1", no_proxy="localhost,127.0.0.1")
for name in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
    ENV.pop(name, None)


def ready(url, proc):
    with httpx.Client(trust_env=False, timeout=2) as client:
        for _ in range(150):
            if proc.poll() is not None:
                raise RuntimeError(f"Process stopped before {url} became ready")
            try:
                if client.get(url).is_success:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
    raise TimeoutError(url)


def stop(proc):
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def run():
    from embeddings import prepare
    prepare()
    with ExitStack() as stack:
        for url in ("http://127.0.0.1:5678/healthz", "http://127.0.0.1:8000/"):
            try:
                httpx.get(url, timeout=1, trust_env=False)
            except httpx.ConnectError:
                continue
            sys.exit(f"Local port already in use at {url}")
        command = [NODE, str(N8N)]
        subprocess.run(command + ["import:workflow", "--input=n8n/peopleflow.json"], env=ENV, check=True)
        subprocess.run(command + ["publish:workflow", "--id=PeopleFlowDemo01"], env=ENV, check=True)
        n8n = subprocess.Popen(command + ["start"], env=ENV)
        stack.callback(stop, n8n)
        ready("http://127.0.0.1:5678/healthz/readiness", n8n)
        api_env = dict(os.environ, N8N_WEBHOOK_URL="http://127.0.0.1:5678/webhook/peopleflow")
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app",
                                "--host", "127.0.0.1", "--port", "8000"], env=api_env)
        stack.callback(stop, api)
        ready("http://127.0.0.1:8000/settings", api)
        if "--test" in sys.argv:
            subprocess.run([sys.executable, "scripts/smoke.py"], check=True)
            subprocess.run([sys.executable, "scripts/telegram_check.py"], check=True)
        else:
            print("Open http://127.0.0.1:8000  |  Ctrl+C to stop", flush=True)
            while api.poll() is None and n8n.poll() is None:
                time.sleep(1)


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        pass
