"""F1 ingestion (BUILD-SPEC §5 step 1, FR-01/FR-03).

Flow: policy .docx -> parse (docx_parse) -> shared Persian normalizer ->
structure-aware chunks (one per ماده, clause_no preserved) -> embed -> store
document + chunk rows. Documents are rows PER VERSION (composite PK
doc_id+version); `ingest_version` marks older versions `superseded` (FR-03:
kept for audit; retrieval uses the active version only).
"""

from __future__ import annotations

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


def ingest_version(
    path: str | Path,
    engine: Engine,
    embedder: EmbeddingProvider,
    mark_superseded: bool = True,
    category: str | None = None,
) -> ParsedPolicyDoc:
    """Ingest one policy docx version. Returns the parsed doc.

    With mark_superseded=True, other versions of the same doc_id become
    `superseded` (FR-03) and this version becomes the single active one.
    """
    parsed = parse_policy_docx(path)

    with Session(engine) as session:
        if mark_superseded:
            others = (
                session.execute(
                    select(Document).where(
                        Document.doc_id == parsed.doc_id, Document.version != parsed.version
                    )
                )
                .scalars()
                .all()
            )
            for doc in others:
                doc.status = "superseded"

        document = session.get(Document, (parsed.doc_id, parsed.version))
        if document is None:
            document = Document(
                doc_id=parsed.doc_id,
                version=parsed.version,
                title=parsed.title,
                doc_type=_doc_type_for(parsed.doc_id),
                effective_date=parsed.effective_date,
                status="active",
            )
            session.add(document)
        else:
            document.status = "active"
            document.title = parsed.title
            document.effective_date = parsed.effective_date

        # clause chunks for THIS version (idempotent re-ingest)
        texts = [normalize_fa(c.text) for c in parsed.clauses]
        vectors = embedder.embed_passages(texts)
        for clause, normalized, vector in zip(parsed.clauses, texts, vectors, strict=False):
            cid = chunk_id_for(parsed.doc_id, parsed.version, clause.clause_no)
            chunk = session.get(Chunk, cid)
            if chunk is None:
                chunk = Chunk(
                    chunk_id=cid,
                    doc_id=parsed.doc_id,
                    version=parsed.version,
                    clause_no=clause.clause_no,
                    text=clause.text,
                    text_normalized=normalized,
                    embedding=vector,
                )
                session.add(chunk)
            else:
                chunk.text = clause.text
                chunk.text_normalized = normalized
                chunk.embedding = vector
        session.commit()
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
