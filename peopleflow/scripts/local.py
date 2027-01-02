"""Download a checksum-pinned GGUF once and run the full local stack."""
from hashlib import sha256
import os
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ.pop("TELEGRAM_CHAT_ID", None)
from pathlib import Path
import subprocess
import sys
import urllib.request
from start import HOME, ready, run, stop

URL = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf"
SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
MODEL = HOME / "qwen.gguf"


def check(path):
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != SHA:
        raise RuntimeError("GGUF checksum mismatch. Verify the file before use.")


def local():
    if not MODEL.exists():
        print("Downloading Qwen2.5 0.5B Instruct (491 MB)…", flush=True)
        tmp = MODEL.with_suffix(".part")
        urllib.request.urlretrieve(URL, tmp)
        check(tmp)
        tmp.replace(MODEL)
    else:
        check(MODEL)
    os.environ.pop("LLM_API_KEY", None)
    os.environ.update(LOCAL_GRAMMAR="1", LLM_BASE_URL="http://127.0.0.1:8081/v1", LLM_MODEL="qwen-local")
    import socket
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 8081))
    command = [os.getenv("MODEL_PYTHON", sys.executable), "-m", "llama_cpp.server",
               "--model", str(MODEL), "--model_alias", "qwen-local", "--n_ctx", "2048",
               "--n_threads", "2", "--n_threads_batch", "2", "--port", "8081",
               "--host", "127.0.0.1", "--chat_format", "chatml"]
    model = subprocess.Popen(command, env=dict(os.environ, OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="1"))
    try:
        ready("http://127.0.0.1:8081/v1/models", model)
        run()
    finally:
        stop(model)


if __name__ == "__main__":
    try:
        local()
    except KeyboardInterrupt:
        pass
