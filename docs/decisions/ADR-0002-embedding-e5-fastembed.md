# ADR-0002 — Embedding model: intfloat/multilingual-e5-large via fastembed (CPU)

- **Status:** Accepted (M2) — supersedes the BGE-M3 default of BUILD-SPEC §7.8.2
- **Date:** 2026-11-19
- **Deciders:** ZCode (build); product owner informed via milestone summary

## Context

BUILD-SPEC mandates **BGE-M3** embeddings (dense, 1024-dim, MIT) with `multilingual-e5`
listed as the documented alternative, and notes Persian quality must be measured on our
own golden set (T1, QUESTIONS.md). No embedding API key is available in the current
environment (deepinfra option needs credentials the user has not provided), so the
§7.8.10 "CPU inference" path applies.

BGE-M3 is not in fastembed's supported ONNX model list (checked 2026-11-19). Running it
via FlagEmbedding/sentence-transformers would pull full PyTorch (~2.5 GB of wheels) onto a
7.7 GB-RAM machine — rejected.

## Decision

- Provider library: **fastembed** (ONNX Runtime, CPU, no torch).
- Model: **intfloat/multilingual-e5-large** (1024-dim — matches the schema's
  `chunk.embedding` Vector(1024); it is the alternative BUILD-SPEC itself names).
- e5 prefix discipline: `passage: ` for chunks, `query: ` for questions (required by the
  e5 family), applied inside `backend/rag/embeddings.py` so callers stay prefix-free.
- A `mock` embedding provider (env `EMBED_PROVIDER=mock`) exists for unit tests that
  should not download 2.2 GB of weights.
- T1 (golden-set quality) is evaluated by `make eval`; if hit-rate disappoints, revisit
  model choice there — do not silently swap models.

## Consequences

- One-time ~2.2 GB model download (HF cache) on first eval/ingest; offline afterwards.
- Lexical leg uses Postgres `to_tsvector('simple', …)` on normalized text — the exact
  Persian-language config remains open (spec §7.8.2 flags it); revisit if eval shows
  lexical misses.
- If an embedding API key becomes available, the provider interface in
  `embeddings.py` is the only swap point (models stay 1024-dim).
