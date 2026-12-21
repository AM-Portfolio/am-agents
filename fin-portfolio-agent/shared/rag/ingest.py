"""Ingestion helpers for knowledge docs, versioned research, and per-user journal notes."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Sequence

from shared.rag.embeddings import embeddings_client
from shared.rag.store import (
    COLLECTION_KNOWLEDGE_KB,
    COLLECTION_MARKET_RESEARCH,
    COLLECTION_USER_MEMORY,
    RagDocument,
    rag_store,
)


def _today_iso() -> str:
    return datetime.now(timezone.utc).date().isoformat()


async def ingest_knowledge_docs(docs: Sequence[dict[str, Any]]) -> int:
    """Ingest SEBI/NSE/tax/AM how-to docs into fin_knowledge_kb (deploy-time job)."""
    if not docs:
        return 0
    texts = [str(d["text"]) for d in docs]
    vectors = await embeddings_client.embed_texts(texts)
    for d, vec in zip(docs, vectors):
        rag_store.upsert(
            collection=COLLECTION_KNOWLEDGE_KB,
            doc=RagDocument(
                doc_id=str(d["doc_id"]),
                text=str(d["text"]),
                source=str(d["source"]),
                title=str(d["title"]),
                section=str(d.get("section") or ""),
                as_of=str(d.get("as_of") or _today_iso()),
                metadata=dict(d.get("metadata") or {}),
            ),
            vector=vec,
        )
    return len(docs)


async def ingest_market_research(
    docs: Sequence[dict[str, Any]],
    *,
    ttl_days: int = 7,
) -> int:
    """Ingest versioned research briefs into fin_market_research with automatic expiry."""
    if not docs:
        return 0
    texts = [str(d["text"]) for d in docs]
    vectors = await embeddings_client.embed_texts(texts)
    default_expiry = time.time() + max(1, ttl_days) * 86400
    for d, vec in zip(docs, vectors):
        rag_store.upsert(
            collection=COLLECTION_MARKET_RESEARCH,
            doc=RagDocument(
                doc_id=str(d["doc_id"]),
                text=str(d["text"]),
                source=str(d["source"]),
                title=str(d["title"]),
                section=str(d.get("section") or ""),
                as_of=str(d.get("as_of") or _today_iso()),
                expires_at=float(d.get("expires_at") or default_expiry),
                metadata=dict(d.get("metadata") or {}),
            ),
            vector=vec,
        )
    return len(docs)


async def ingest_journal_note(
    *,
    user_id: str,
    entry_id: str,
    text: str,
    title: str = "Trade Journal Entry",
    metadata: dict[str, Any] | None = None,
) -> None:
    """Embed and upsert a single user journal note into fin_user_memory (called on journal write)."""
    vec = await embeddings_client.embed_query(text)
    rag_store.upsert(
        collection=COLLECTION_USER_MEMORY,
        doc=RagDocument(
            doc_id=f"journal:{user_id}:{entry_id}",
            text=text,
            source=f"journal://{entry_id}",
            title=title,
            section="user_journal",
            as_of=_today_iso(),
            user_id=user_id,
            metadata=dict(metadata or {}),
        ),
        vector=vec,
    )
