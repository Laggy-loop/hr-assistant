"""Embedding providers for the RAG pipeline (M2).

Default: fastembed/ONNX `intfloat/multilingual-e5-large` on CPU — see
docs/decisions/ADR-0002-embedding-e5-fastembed.md (BGE-M3 is not available in
ONNX runtimes; e5 is BUILD-SPEC §7.8.2's named alternative).

e5 prefix discipline: passages get "passage: ", queries get "query: " — applied
here so callers pass plain text.

Env: EMBED_PROVIDER = fastembed (default) | mock ; EMBED_MODEL overrides the
model id (model ids from env, never hard-coded in call sites).
"""

from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from typing import Any

EMBED_MODEL_DEFAULT = "intfloat/multilingual-e5-large"
EMBED_DIM = 1024
_PASSAGE_PREFIX = "passage: "
_QUERY_PREFIX = "query: "

# Model caches default to a cwd-relative .cache (repo root when run via make/
# scripts; /app/.cache in the container, mounted from the host) because the
# system drive may be nearly full and the e5 model is ~2.2 GB. Override with
# HF_HOME / FASTEMBED_CACHE_DIR.
os.environ.setdefault("HF_HOME", os.path.join(os.environ.get("HR_CACHE_DIR") or ".cache", "hf"))


class EmbeddingProvider:
    dim: int = EMBED_DIM
    # Provenance label stored on every chunk. Retrieval refuses a knowledge base
    # that mixes models (their vectors are not comparable), so it must be the
    # real model id - "unknown" everywhere would blind that guard.
    model: str = "unknown"

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def embed_query(self, text: str) -> list[float]:
        raise NotImplementedError


class FastembedE5(EmbeddingProvider):
    """CPU ONNX embeddings; downloads weights on first use, cached afterwards."""

    dim = EMBED_DIM

    def __init__(self, model: str | None = None) -> None:
        # empty env vars (e.g. "EMBED_MODEL=" in .env) must fall back to the default
        self._model_id = model or os.environ.get("EMBED_MODEL") or EMBED_MODEL_DEFAULT
        self.model = self._model_id
        self._model: Any = None

    def _ensure_model(self) -> Any:
        if self._model is None:
            from pathlib import Path

            from fastembed import TextEmbedding

            cache_dir = os.environ.get(
                "FASTEMBED_CACHE_DIR",
                os.path.join(os.environ.get("HR_CACHE_DIR") or ".cache", "fastembed"),
            )
            Path(cache_dir).mkdir(parents=True, exist_ok=True)
            self._model = TextEmbedding(self._model_id, cache_dir=cache_dir)
        return self._model

    def _run(self, prefixed: list[str]) -> list[list[float]]:
        model = self._ensure_model()
        return [list(map(float, vec)) for vec in model.embed(prefixed)]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._run([_PASSAGE_PREFIX + t for t in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._run([_QUERY_PREFIX + text])[0]


class MockEmbedding(EmbeddingProvider):
    """Deterministic hash vectors for tests — no network, no model download.

    Not semantically meaningful: only for structural tests (RRF fusion,
    supersede logic, storage). Acceptance runs use the real provider.
    """

    model = "mock"

    def __init__(self, dim: int = EMBED_DIM) -> None:
        self.dim = dim

    def _vec(self, text: str) -> list[float]:
        seed = hashlib.sha256(text.encode("utf-8")).digest()
        # deterministic pseudo-embedding: repeat digest to dim
        raw = (seed * ((self.dim // len(seed)) + 1))[: self.dim]
        return [b / 255.0 for b in raw]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


@lru_cache(maxsize=1)
def get_embedding_provider() -> EmbeddingProvider:
    provider = os.environ.get("EMBED_PROVIDER", "fastembed").lower()
    if provider == "mock":
        return MockEmbedding()
    if provider == "fastembed":
        return FastembedE5()
    raise ValueError(f"unknown EMBED_PROVIDER: {provider!r} (fastembed | mock)")
