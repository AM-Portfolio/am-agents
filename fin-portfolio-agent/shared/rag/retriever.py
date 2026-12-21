"""
retrieve_financial_knowledge — Hybrid RAG tool for Fin Agents 2.0.

Live prices, holdings, and P&L MUST come from MCP tools.
This tool retrieves rules, AM product docs, versioned research, and JWT-scoped user notes,
always returning explicit source citations.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from shared.core.config import settings
from shared.mcp_ext.tools import bound_mcp_user_id
from shared.rag.embeddings import embeddings_client
from shared.rag.store import (
    COLLECTION_KNOWLEDGE_KB,
    COLLECTION_USER_MEMORY,
    UserIsolationError,
    VALID_COLLECTIONS,
    rag_store,
)

logger = logging.getLogger(__name__)


async def retrieve_financial_knowledge(
    query: str,
    collection: str = COLLECTION_KNOWLEDGE_KB,
    top_k: int | None = None,
    metadata_filter: dict[str, Any] | None = None,
) -> str:
    """
    [rag] Hybrid search over financial knowledge, research, or the user's own journal notes.
    Returns passages with mandatory citations. Never use for live prices, holdings, or P&L.
    """
    if not settings.RAG_ENABLED:
        return json.dumps({"results": [], "citations": [], "disabled": True})

    if collection not in VALID_COLLECTIONS:
        return json.dumps({"error": "INVALID_COLLECTION", "valid": sorted(VALID_COLLECTIONS)})

    k = top_k if top_k and top_k > 0 else settings.RAG_TOP_K
    user_id: str | None = None
    if collection == COLLECTION_USER_MEMORY:
        # Always bind strictly to JWT sub / request context — fail closed if missing.
        user_id = bound_mcp_user_id()

    try:
        query_vec = await embeddings_client.embed_query(query)
        hits = rag_store.search_hybrid(
            collection=collection,
            query=query,
            query_vector=query_vec,
            top_k=k,
            user_id=user_id,
            metadata_filter=metadata_filter,
        )
    except UserIsolationError as exc:
        logger.warning("RAG user isolation blocked access: %s", exc)
        return json.dumps({"error": "USER_ISOLATION_REQUIRED", "detail": str(exc), "results": []})
    except Exception as exc:
        logger.error("RAG retrieval failed: %s", exc)
        return json.dumps({"error": "RAG_RETRIEVAL_FAILED", "detail": str(exc), "results": []})

    results = []
    citations = []
    for hit in hits:
        cit = hit.citation()
        citations.append(cit)
        results.append(
            {
                "docId": hit.doc_id,
                "text": hit.text,
                "score": hit.score,
                "citation": cit,
            }
        )

    return json.dumps(
        {
            "collection": collection,
            "count": len(results),
            "results": results,
            "citations": citations,
            "notice": "Citations are mandatory when referencing these passages. Use MCP tools for live numbers.",
        }
    )
