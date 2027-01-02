"""Embed Indonesian policy excerpts locally. Build a fresh sqlite-vec index per process."""
from pathlib import Path
import sqlite3
import threading

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
import sqlite_vec

HOME = Path(__file__).resolve().parents[1] / ".demo"


class Index:
    def __init__(self, policies):
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(HOME / "model_quantized.onnx"), opt,
                                            providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(str(HOME / "tokenizer.json"))
        self.lock = threading.Lock()
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.enable_load_extension(True)
        try:
            sqlite_vec.load(self.db)
        finally:
            self.db.enable_load_extension(False)
        self.db.execute("CREATE VIRTUAL TABLE handbook USING vec0(embedding float[384] distance_metric=cosine)")
        self.policies = policies
        with self.db:
            for ix, p in enumerate(policies, 1):
                vec = self.embed("passage: " + p["topic"] + ". " + p["text"])
                self.db.execute("INSERT INTO handbook(rowid,embedding) VALUES(?,?)", (ix, vec))

    def embed(self, text):
        tokens = self.tok.encode(text)
        inputs = {name: np.array([arr[:512]], dtype=np.int64) for name, arr in
                  [("input_ids", tokens.ids), ("attention_mask", tokens.attention_mask),
                   ("token_type_ids", tokens.type_ids)]}
        hidden = self.session.run(None, {x.name: inputs[x.name] for x in self.session.get_inputs()})[0][0]
        vec = hidden[np.array(tokens.attention_mask[:512], dtype=bool)].mean(axis=0)
        return (vec / np.linalg.norm(vec)).astype("<f4").tobytes()

    def search(self, question):
        with self.lock:
            hits = self.db.execute("SELECT rowid, distance FROM handbook WHERE embedding MATCH ? AND k=2 "
                                   "ORDER BY distance", (self.embed("query: " + question),)).fetchall()
        return [(self.policies[i-1], round(1 - distance, 5)) for i, distance in hits]
