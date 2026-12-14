"""Pin model *and* tokenizer. No implicit network I/O at startup."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.request import urlopen

MODEL = "Xenova/bge-small-zh-v1.5"
REVISION = "75c43b069aac4d136ba6bc1122f995fedcfd2781"
FILES = {
    "onnx/model_quantized.onnx": "15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc",
    "tokenizer.json": "48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26",
}
DEFAULT = Path(__file__).resolve().parents[1] / ".local" / "bge"
DIRECTORY = Path(os.getenv("TRACE_MODEL_DIR", str(DEFAULT)))


def valid(path: Path, expected: str) -> bool:
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected


def install(folder=DIRECTORY):
    folder.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        path = folder / Path(name).name
        if valid(path, digest):
            continue
        print("Downloading", name)
        with urlopen(
            f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}", timeout=90
        ) as response:
            content = response.read(30_000_000)
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"SHA-256 mismatch: {name}")
        tmp = path.with_suffix(".part")
        tmp.write_bytes(content)
        tmp.replace(path)
    print("BGE model verified.")


class Encoder:
    def __init__(self, folder=DIRECTORY):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, digest in FILES.items():
            if not valid(folder / Path(name).name, digest):
                raise ValueError(f"Missing or damaged model file: {name}")
        self.np = np
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding()
        settings = ort.SessionOptions()
        settings.intra_op_num_threads = min(4, os.cpu_count() or 1)
        self.session = ort.InferenceSession(
            str(folder / "model_quantized.onnx"), settings, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts, query=False):
        np = self.np
        result = []
        for i in range(0, len(texts), 8):
            batch = texts[i : i + 8]
            if query:
                batch = ["为这个句子生成表示以用于检索相关文章：" + text for text in batch]
            encoded = self.tokenizer.encode_batch(batch)
            inputs = {
                key: np.asarray([getattr(x, attr) for x in encoded], dtype=np.int64)
                for key, attr in (
                    ("input_ids", "ids"),
                    ("attention_mask", "attention_mask"),
                    ("token_type_ids", "type_ids"),
                )
            }
            vectors = self.session.run(None, inputs)[0][:, 0]
            result.append(
                vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)
            )
        return np.concatenate(result)


def load_encoder(required=False):
    if not required and not (DIRECTORY / "model_quantized.onnx").exists():
        return None
    return Encoder()


if __name__ == "__main__":
    install()
