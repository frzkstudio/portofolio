"""Fetch a pinned local multilingual E5 encoder. Run once before starting the desk."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlretrieve

HOME = Path(__file__).resolve().parents[1] / ".demo"
URL = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/main/"
FILES = {
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"
}


def prepare():
    HOME.mkdir(exist_ok=True)
    for remote, digest in FILES.items():
        final = HOME / Path(remote).name
        path = final if final.exists() else final.with_suffix(".part")
        if path != final:
            print("Downloading", remote, flush=True)
            urlretrieve(URL + remote, path)
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {path.name}")
        if path != final:
            path.replace(final)


if __name__ == "__main__":
    prepare()
