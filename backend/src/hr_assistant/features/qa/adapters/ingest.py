"""F1 ingestion (BUILD-SPEC §5 step 1, FR-01/FR-03).

Flow: policy .docx -> parse (docx_parse) -> shared Persian normalizer ->
structure-aware chunks (one per ماده, clause_no preserved) -> embed -> store
document + chunk rows. Documents are rows PER VERSION (composite PK
doc_id+version); `ingest_version` marks older versions `superseded` (FR-03:
kept for audit; retrieval uses the active version only).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from hr_assistant.core.persian_text import normalize_fa
from hr_assistant.features.qa.adapters.docx_parse import ParsedPolicyDoc, parse_policy_docx
from hr_assistant.features.qa.adapters.embeddings import EmbeddingProvider
from hr_assistant.platform.db.models import Chunk, Document


def chunk_id_for(doc_id: str, version: str, clause_no: str) -> str:
    return f"{doc_id}:{version}:ماده-{clause_no}"


def _doc_type_for(doc_id: str) -> str:
    suffix = doc_id.split("-", 1)[-1]
    return suffix if suffix in {"leave", "insurance", "benefits", "labor"} else "other"


def ingest_parsed(
    engine: Engine,
    doc_id: str,
    title: str,
    version: str,
    effective_date: date,
    category: str,
    clauses: list,
    embedder: EmbeddingProvider,
    mark_superseded: bool = True,
    source_sha256: str | None = None,
    uploaded_by: str | None = None,
) -> None:
    """Store one parsed document version (shared by docx and PDF flows).

    FR-KB-02: identical content (same sha256) under a NEW (doc, version) is a
    duplicate -> ValueError (API maps to 409); re-ingesting the SAME doc/version
    stays idempotent. With mark_superseded=True older versions become superseded.
    """
    sha = source_sha256
    with Session(engine) as session:
        if sha:
            same_content = session.execute(
                select(Document.doc_id, Document.version).where(Document.source_sha256 == sha)
            ).first()
            if same_content is not None and (same_content[0], same_content[1]) != (doc_id, version):
                raise ValueError(
                    f"duplicate content: already ingested as {same_content[0]}@{same_content[1]}"
                )
        if mark_superseded:
            others = (
                session.execute(
                    select(Document).where(Document.doc_id == doc_id, Document.version != version)
                )
                .scalars()
                .all()
            )
            for doc in others:
                doc.status = "superseded"

        document = session.get(Document, (doc_id, version))
        if document is None:
            document = Document(
                doc_id=doc_id,
                version=version,
                title=title,
                doc_type=_doc_type_for(doc_id),
                # stored, not just accepted: kb_access and the citation label
                # both read it - a dropped value files ministry law as company
                # policy and silently bypasses a per-category restriction
                category=category,
                effective_date=effective_date,
                status="active",
                source_sha256=sha,
                uploaded_by=uploaded_by,
            )
            session.add(document)
        else:
            document.status = "active"
            document.title = title
            document.effective_date = effective_date
            document.category = category
            if sha:
                document.source_sha256 = sha
            document.uploaded_by = uploaded_by

        # clause chunks for THIS version (idempotent re-ingest)
        texts = [normalize_fa(c.text) for c in clauses]
        vectors = embedder.embed_passages(texts)
        for clause, normalized, vector in zip(clauses, texts, vectors, strict=False):
            cid = chunk_id_for(doc_id, version, clause.clause_no)
            chunk = session.get(Chunk, cid)
            embed_model = getattr(embedder, "model", None) or "unknown"
            if chunk is None:
                chunk = Chunk(
                    chunk_id=cid,
                    doc_id=doc_id,
                    version=version,
                    clause_no=clause.clause_no,
                    text=clause.text,
                    text_normalized=normalized,
                    embedding=vector,
                    token_count=len(normalized.split()),
                    embed_model=str(embed_model),
                )
                session.add(chunk)
            else:
                chunk.text = clause.text
                chunk.text_normalized = normalized
                chunk.embedding = vector
                chunk.token_count = len(normalized.split())
                chunk.embed_model = str(embed_model)
        session.commit()


def ingest_version(
    path: str | Path,
    engine: Engine,
    embedder: EmbeddingProvider,
    mark_superseded: bool = True,
    category: str | None = None,
    uploaded_by: str | None = None,
) -> ParsedPolicyDoc:
    """Ingest one policy docx version. Returns the parsed doc.

    With mark_superseded=True, other versions of the same doc_id become
    `superseded` (FR-03) and this version becomes the single active one.
    """
    import hashlib

    parsed = parse_policy_docx(path)
    sha = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    ingest_parsed(
        engine,
        doc_id=parsed.doc_id,
        title=parsed.title,
        version=parsed.version,
        effective_date=parsed.effective_date,
        category=category or parsed.category,
        clauses=parsed.clauses,
        embedder=embedder,
        mark_superseded=mark_superseded,
        source_sha256=sha,
        uploaded_by=uploaded_by,
    )
    return parsed


def ingest_corpus_dir(
    corpus_dir: str | Path,
    engine: Engine,
    embedder: EmbeddingProvider,
    mark_superseded: bool = True,
) -> dict[str, str]:
    """Ingest every policies/*.docx in a generated-data dir. Returns doc_id -> version."""
    versions: dict[str, str] = {}
    for path in sorted((Path(corpus_dir) / "policies").glob("*.docx")):
        parsed = ingest_version(path, engine, embedder, mark_superseded=mark_superseded)
        versions[parsed.doc_id] = parsed.version
    return versions
