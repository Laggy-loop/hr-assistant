-- Runs once on first container start (docker-entrypoint-initdb.d).
-- The pgvector extension is required for chunk embeddings (BUILD-SPEC §3).
CREATE EXTENSION IF NOT EXISTS vector;
