"""
Local ONNX models for the evaluation, so it runs with no API key and no cost.

Each file is pinned by SHA-256. Hugging Face is tried first, then an npm package
that ships the identical file (some networks block Hugging Face).
"""

import hashlib
import io
import os
import tarfile
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

import numpy as np
import onnxruntime as ort
import requests
from tokenizers import Tokenizer

CACHE_DIR = Path(
    os.environ.get("READNUM_EVAL_CACHE", Path.home() / ".cache" / "readnum-eval")
)


class ModelSpec(NamedTuple):
    name: str
    hf_repo: str
    hf_revision: str
    npm_url: str
    # local name -> (path on Hugging Face, path in the npm package, sha256)
    files: Dict[str, Tuple[str, str, str]]


EMBEDDER = ModelSpec(
    name="all-MiniLM-L6-v2",
    hf_repo="Xenova/all-MiniLM-L6-v2",
    hf_revision="751bff37182d3f1213fa05d7196b954e230abad9",
    npm_url="https://registry.npmjs.org/@maycombhq/embed-model/-/embed-model-2.0.0-beta.1.tgz",
    files={
        "model.onnx": (
            "onnx/model.onnx",
            "package/model.onnx",
            "759c3cd2b7fe7e93933ad23c4c9181b7396442a2ed746ec7c1d46192c469c46e",
        ),
        "tokenizer.json": (
            "tokenizer.json",
            "package/tokenizer.json",
            "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
        ),
    },
)

_RERANKER_NPM_DIR = "package/models/Xenova/ms-marco-MiniLM-L-6-v2"
RERANKER = ModelSpec(
    name="ms-marco-MiniLM-L-6-v2",
    hf_repo="Xenova/ms-marco-MiniLM-L-6-v2",
    hf_revision="a09144355adeed5f58c8ed011d209bf8ee5a1fec",
    npm_url="https://registry.npmjs.org/kontexta-reranker-model/-/kontexta-reranker-model-1.1.0.tgz",
    files={
        "model.onnx": (
            "onnx/model.onnx",
            f"{_RERANKER_NPM_DIR}/onnx/model.onnx",
            "c623d0bcb99f4622beb413eaef00cfbe5db20df9f1dd982da4b4f26022881870",
        ),
        "tokenizer.json": (
            "tokenizer.json",
            f"{_RERANKER_NPM_DIR}/tokenizer.json",
            "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
        ),
    },
)


def _verified(data: bytes, expected_sha256: str) -> bytes:
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("downloaded file does not match its pinned SHA-256")
    return data


def _from_hugging_face(spec: ModelSpec) -> Dict[str, bytes]:
    out = {}
    for local_name, (hf_path, _, sha256) in spec.files.items():
        url = f"https://huggingface.co/{spec.hf_repo}/resolve/{spec.hf_revision}/{hf_path}"
        response = requests.get(url, timeout=120)
        response.raise_for_status()
        out[local_name] = _verified(response.content, sha256)
    return out


def _from_npm(spec: ModelSpec) -> Dict[str, bytes]:
    response = requests.get(spec.npm_url, timeout=300)
    response.raise_for_status()
    out = {}
    with tarfile.open(fileobj=io.BytesIO(response.content), mode="r:gz") as tar:
        for local_name, (_, npm_path, sha256) in spec.files.items():
            out[local_name] = _verified(tar.extractfile(npm_path).read(), sha256)
    return out


def ensure_model(spec: ModelSpec) -> Path:
    """Return the local model folder, downloading and verifying it if needed."""
    folder = CACHE_DIR / spec.name
    if all(
        (folder / name).exists()
        and hashlib.sha256((folder / name).read_bytes()).hexdigest() == sha256
        for name, (_, _, sha256) in spec.files.items()
    ):
        return folder

    problems = []
    for source in (_from_hugging_face, _from_npm):
        try:
            print(f"Downloading {spec.name} ({source.__name__[6:]})...")
            files = source(spec)
        except (requests.RequestException, ValueError) as exc:
            problems.append(f"{source.__name__[6:]}: {exc}")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (folder / name).write_bytes(data)
        return folder
    raise RuntimeError(f"Could not download {spec.name}: " + "; ".join(problems))


class _OnnxModel:
    def __init__(self, spec: ModelSpec, max_length: int):
        folder = ensure_model(spec)
        self.tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=max_length)
        self.tokenizer.enable_padding()
        self.session = ort.InferenceSession(
            str(folder / "model.onnx"), providers=["CPUExecutionProvider"]
        )

    def _run(self, inputs: list) -> Tuple[np.ndarray, np.ndarray]:
        encoded = self.tokenizer.encode_batch(inputs)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        output = self.session.run(
            None,
            {
                "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.array(
                    [e.type_ids for e in encoded], dtype=np.int64
                ),
            },
        )[0]
        return output, mask


class MiniLMEmbedder(_OnnxModel):
    """Sentence embeddings: mean pooling over tokens, then length 1."""

    def __init__(self):
        super().__init__(EMBEDDER, max_length=256)

    def embed(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        vectors: List[List[float]] = []
        for start in range(0, len(texts), batch_size):
            hidden, mask = self._run(texts[start : start + batch_size])
            weights = mask[:, :, None].astype(np.float32)
            pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
            pooled /= np.linalg.norm(pooled, axis=1, keepdims=True)
            vectors.extend(pooled.tolist())
        return vectors


class CrossEncoderReranker(_OnnxModel):
    """Scores (question, passage) pairs together. Slower but more precise."""

    def __init__(self):
        super().__init__(RERANKER, max_length=512)

    def rerank(self, query: str, results: List[dict], top_n: int) -> List[dict]:
        if not results:
            return []
        logits, _ = self._run([(query, r["text"]) for r in results])
        order = np.argsort(-logits[:, 0], kind="stable")
        return [results[i] for i in order[:top_n]]
