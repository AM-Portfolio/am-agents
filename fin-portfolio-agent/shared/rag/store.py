"""
Qdrant-backed vector store for Fin Agents 2.0 RAG collections:
  - fin_knowledge_kb      (SEBI, NSE, tax, AM how-to docs — shared)
  - fin_market_research   (versioned filings / briefs with expiry — shared)
  - fin_user_memory       (journal notes & saved theses — STRICT JWT sub isolation)
"""
from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field
from typing import Any

from shared.core.config import settings

logger = logging.getLogger(__name__)

COLLECTION_KNOWLEDGE_KB = "fin_knowledge_kb"
COLLECTION_MARKET_RESEARCH = "fin_market_research"
COLLECTION_USER_MEMORY = "fin_user_memory"

VALID_COLLECTIONS = frozenset(
    {
        COLLECTION_KNOWLEDGE_KB,
        COLLECTION_MARKET_RESEARCH,
        COLLECTION_USER_MEMORY,
    }
)


class UserIsolationError(PermissionError):
    """Raised when fin_user_memory is accessed without a valid user_id."""


@dataclass
class RagDocument:
    doc_id: str
    text: str
    source: str
    title: str
    section: str = ""
    as_of: str = ""
    user_id: str | None = None
    expires_at: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RagHit:
    doc_id: str
    text: str
    score: float
    source: str
    title: str
    section: str = ""
    as_of: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def citation(self) -> dict[str, str]:
        return {
            "source": self.source,
            "title": self.title,
            "section": self.section,
            "asOf": self.as_of,
        }


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _lexical_score(query: str, text: str) -> float:
    q_terms = {t for t in query.lower().split() if len(t) > 1}
    if not q_terms:
        return 0.0
    t_lower = text.lower()
    hits = sum(1 for term in q_terms if term in t_lower)
    return hits / len(q_terms)


def _validate_user_id(user_id: str | None) -> str:
    uid = (user_id or "").strip()
    if not uid or uid in {"anonymous", "-", "unknown"}:
        raise UserIsolationError("fin_user_memory requires an authenticated JWT user_id.")
    return uid


class QdrantRagStore:
    """
    Hybrid vector + keyword store backed by Qdrant when QDRANT_URL is reachable,
    with an in-process deterministic fallback for local dev & unit tests.
    """

    def __init__(self) -> None:
        self._memory: dict[str, dict[str, tuple[list[float], RagDocument]]] = {
            c: {} for c in VALID_COLLECTIONS
        }
        self._qdrant = None
        self._qdrant_checked = False

    def _get_qdrant(self):
        if self._qdrant_checked:
            return self._qdrant
        self._qdrant_checked = True
        url = (settings.QDRANT_URL or "").strip()
        if not url:
            return None
        try:
            from qdrant_client import QdrantClient  # type: ignore

            client = QdrantClient(
                url=url,
                api_key=(settings.QDRANT_API_KEY or None),
                timeout=5.0,
            )
            client.get_collections()
            self._qdrant = client
            logger.info("QdrantRagStore connected to %s", url)
        except Exception as exc:
            logger.warning("QdrantRagStore using in-process fallback (%s)", exc)
            self._qdrant = None
        return self._qdrant

    def upsert(
        self,
        *,
        collection: str,
        doc: RagDocument,
        vector: list[float],
    ) -> None:
        if collection not in VALID_COLLECTIONS:
            raise ValueError(f"Unknown RAG collection: {collection}")
        if collection == COLLECTION_USER_MEMORY:
            doc.user_id = _validate_user_id(doc.user_id)

        q = self._get_qdrant()
        if q is not None:
            from qdrant_client.models import Distance, PointStruct, VectorParams  # type: ignore

            existing = {c.name for c in q.get_collections().collections}
            if collection not in existing:
                q.create_collection(
                    collection_name=collection,
                    vectors_config=VectorParams(size=len(vector), distance=Distance.COSINE),
                )
            payload = {
                "doc_id": doc.doc_id,
                "text": doc.text,
                "source": doc.source,
                "title": doc.title,
                "section": doc.section,
                "as_of": doc.as_of,
                "user_id": doc.user_id,
                "expires_at": doc.expires_at,
                "metadata": doc.metadata,
            }
            q.upsert(
                collection_name=collection,
                points=[PointStruct(id=abs(hash(doc.doc_id)) % (2**63), vector=vector, payload=payload)],
            )
            return

        self._memory[collection][doc.doc_id] = (list(vector), doc)

    def search_hybrid(
        self,
        *,
        collection: str,
        query: str,
        query_vector: list[float],
        top_k: int = 5,
        user_id: str | None = None,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[RagHit]:
        if collection not in VALID_COLLECTIONS:
            raise ValueError(f"Unknown RAG collection: {collection}")

        required_uid: str | None = None
        if collection == COLLECTION_USER_MEMORY:
            required_uid = _validate_user_id(user_id)

        now = time.time()
        q = self._get_qdrant()
        candidates: list[tuple[float, RagDocument]] = []

        if q is not None:
            from qdrant_client.models import FieldCondition, Filter, MatchValue  # type: ignore

            must = []
            if required_uid is not None:
                must.append(FieldCondition(key="user_id", match=MatchValue(value=required_uid)))
            for k, v in (metadata_filter or {}).items():
                must.append(FieldCondition(key=f"metadata.{k}", match=MatchValue(value=v)))

            q_filter = Filter(must=must) if must else None
            points = q.search(
                collection_name=collection,
                query_vector=query_vector,
                query_filter=q_filter,
                limit=max(top_k * 3, 15),
            )
            for p in points:
                pl = p.payload or {}
                doc = RagDocument(
                    doc_id=str(pl.get("doc_id") or p.id),
                    text=str(pl.get("text") or ""),
                    source=str(pl.get("source") or ""),
                    title=str(pl.get("title") or ""),
                    section=str(pl.get("section") or ""),
                    as_of=str(pl.get("as_of") or ""),
                    user_id=pl.get("user_id"),
                    expires_at=pl.get("expires_at"),
                    metadata=dict(pl.get("metadata") or {}),
                )
                candidates.append((float(p.score), doc))
        else:
            for vec, doc in self._memory[collection].values():
                if required_uid is not None and doc.user_id != required_uid:
                    continue
                if metadata_filter and any(
                    doc.metadata.get(k) != v for k, v in metadata_filter.items()
                ):
                    continue
                dense = _cosine_similarity(query_vector, vec)
                candidates.append((dense, doc))

        scored: list[RagHit] = []
        for dense_score, doc in candidates:
            # Fail-closed double check on user isolation & expiry
            if required_uid is not None and doc.user_id != required_uid:
                continue
            if doc.expires_at is not None and doc.expires_at <= now:
                continue
            lex = _lexical_score(query, f"{doc.title} {doc.section} {doc.text}")
            combined = round(0.70 * dense_score + 0.30 * lex, 4)
            scored.append(
                RagHit(
                    doc_id=doc.doc_id,
                    text=doc.text,
                    score=combined,
                    source=doc.source,
                    title=doc.title,
                    section=doc.section,
                    as_of=doc.as_of,
                    metadata=doc.metadata,
                )
            )

        scored.sort(key=lambda h: h.score, reverse=True)
        return scored[:top_k]

    def clear(self) -> None:
        for col in self._memory.values():
            col.clear()


rag_store = QdrantRagStore()
