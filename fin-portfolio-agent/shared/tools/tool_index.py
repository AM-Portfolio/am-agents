"""
tool_index.py
=============
ChromaDB-backed vector index for dynamic tool retrieval over the MCP product catalog.

Indexes CATALOG_SCHEMAS (+ core). Never dumps the full catalog into the LLM —
retrieve_tools returns top-k schemas; fallback is core allowlist only.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

_chroma_client = None
_collection = None
_embed_model = None
_cross_encoder = None
_cross_encoder_tried = False


def _retrieve_mode() -> str:
    try:
        from shared.core.config import settings

        mode = (settings.MCP_RETRIEVE_MODE or "hybrid").strip().lower()
        return mode if mode in {"hybrid", "keyword"} else "hybrid"
    except Exception:  # noqa: BLE001
        return "hybrid"


def _init_chroma():
    """Initialise ChromaDB + embed model (once). CrossEncoder is lazy."""
    global _chroma_client, _collection, _embed_model

    if _collection is not None:
        return

    if _retrieve_mode() == "keyword":
        return

    try:
        import chromadb
        from sentence_transformers import SentenceTransformer

        _chroma_client = chromadb.Client()
        _collection = _chroma_client.get_or_create_collection(
            name="tools",
            metadata={"hnsw:space": "cosine"},
        )
        _embed_model = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("ToolIndex: ChromaDB + embed model initialised.")
    except Exception as exc:  # noqa: BLE001
        _chroma_client = None
        _collection = None
        _embed_model = None
        logger.debug("ToolIndex: Chroma unavailable (%s) — keyword/core fallback.", exc)


def _ensure_cross_encoder():
    global _cross_encoder, _cross_encoder_tried
    if _cross_encoder_tried or _cross_encoder is not None:
        return
    _cross_encoder_tried = True
    try:
        from sentence_transformers import CrossEncoder

        _cross_encoder = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
        logger.info("ToolIndex: CrossEncoder loaded for re-ranking.")
    except Exception as exc:  # noqa: BLE001
        _cross_encoder = None
        logger.debug("ToolIndex: CrossEncoder unavailable (%s).", exc)


def _all_indexable_schemas() -> List[Dict[str, Any]]:
    from shared.mcp_ext.catalog import CATALOG_SCHEMAS
    from shared.mcp_ext.tools import core_tool_schemas

    by_name: dict[str, dict] = {}
    for t in core_tool_schemas():
        name = t.get("function", {}).get("name")
        if name:
            by_name[name] = t
    for name, schema in CATALOG_SCHEMAS.items():
        by_name.setdefault(name, schema)
    return list(by_name.values())


def schema_lookup() -> dict[str, dict]:
    """name → OpenAI tool schema (core + catalog)."""
    from shared.mcp_ext.catalog import CATALOG_SCHEMAS
    from shared.mcp_ext.tools import core_tool_schemas

    out: dict[str, dict] = {}
    for t in core_tool_schemas():
        name = t.get("function", {}).get("name")
        if name:
            out[name] = t
    out.update(CATALOG_SCHEMAS)
    return out


def _schema_lookup() -> dict[str, dict]:
    return schema_lookup()


def _core_only_schemas() -> List[Dict[str, Any]]:
    from shared.mcp_ext.tools import core_tool_schemas

    return [_strip_meta(t) for t in core_tool_schemas()]


def index_all_tools(tools: List[Dict[str, Any]] | None = None) -> int:
    """
    Embed catalog (+ core) tools into ChromaDB.

    Pass tools= explicit list of OpenAI-style schemas, or None to use catalog+core.
    """
    _init_chroma()
    schemas = tools if tools is not None else _all_indexable_schemas()

    if _collection is None or _embed_model is None:
        logger.warning(
            "ToolIndex: ChromaDB not available – skipping indexing (count=%d schemas ready).",
            len(schemas),
        )
        return 0

    docs, ids, metadatas = [], [], []
    for tool in schemas:
        if tool.get("type") != "function":
            continue
        fn = tool["function"]
        name: str = fn["name"]
        description: str = fn.get("description", name)
        meta = tool.get("_meta", {}) or {}
        path = meta.get("path", "") or meta.get("service", "")
        param_names = ", ".join(fn.get("parameters", {}).get("properties", {}).keys())
        embed_text = f"{name}: [{path}] {description}. params: {param_names}"
        docs.append(embed_text)
        ids.append(name)
        metadatas.append(
            {
                "name": name,
                "path": str(path),
                "description": description[:500],
            }
        )

    if not docs:
        logger.warning("ToolIndex: no tools to index.")
        return 0

    embeddings = _embed_model.encode(docs, show_progress_bar=False).tolist()
    _collection.upsert(documents=docs, embeddings=embeddings, ids=ids, metadatas=metadatas)
    logger.info("ToolIndex: indexed %d tools into ChromaDB.", len(docs))
    return len(docs)


def keyword_search(query: str, top_k: int = 10) -> List[str]:
    """Lexical search over catalog + core schema names/descriptions."""
    query_l = (query or "").lower()
    scores: list[tuple[str, int]] = []
    for tool in _all_indexable_schemas():
        fn = tool.get("function") or {}
        name = str(fn.get("name") or "")
        if not name:
            continue
        description = str(fn.get("description") or "").lower()
        meta = tool.get("_meta") or {}
        path = str(meta.get("service") or meta.get("path") or "").lower()
        name_lower = name.lower()
        score = 0
        if query_l and query_l in path:
            score += 10
        if query_l and query_l in name_lower:
            score += 8
        for kw in query_l.split():
            if not kw:
                continue
            if kw in name_lower:
                score += 2
            if kw in path:
                score += 3
            if kw in description:
                score += 1
        if score > 0:
            scores.append((name, score))
    scores.sort(key=lambda x: x[1], reverse=True)
    return [s[0] for s in scores[:top_k]]


def retrieve_tools(query: str, top_k: int = 8) -> List[Dict[str, Any]]:
    """
    Hybrid (or keyword) search. Returns OpenAI tool schemas.
    On failure / no Chroma: core allowlist only (never full catalog dump).
    """
    from shared.observability.agent_log import log_agent_event
    from shared.observability.log_events import AgentLogEvent

    lookup = _schema_lookup()
    mode = _retrieve_mode()
    qhash = hashlib.sha256((query or "").encode("utf-8")).hexdigest()[:12]

    def _resolve(names: List[str]) -> List[Dict[str, Any]]:
        out = []
        for n in names:
            schema = lookup.get(n)
            if schema:
                out.append(_strip_meta(schema))
        return out

    if mode == "keyword" or not query:
        names = keyword_search(query, top_k=max(top_k * 2, 20))
        tools = _resolve(names)[:top_k]
        if not tools:
            tools = _core_only_schemas()[:top_k]
        log_agent_event(
            logger,
            AgentLogEvent.MCP_RETRIEVE,
            mode="keyword",
            query_hash=qhash,
            count=len(tools),
            tools=[t["function"]["name"] for t in tools[:8]],
        )
        return tools

    _init_chroma()
    if _collection is None or _embed_model is None:
        tools = _core_only_schemas()[:top_k]
        log_agent_event(
            logger,
            AgentLogEvent.MCP_RETRIEVE,
            mode="core_fallback",
            query_hash=qhash,
            count=len(tools),
            tools=[t["function"]["name"] for t in tools[:8]],
        )
        return tools

    try:
        count = _collection.count()
        if count <= 0:
            return _core_only_schemas()[:top_k]

        query_embedding = _embed_model.encode([query], show_progress_bar=False).tolist()
        v_results = _collection.query(
            query_embeddings=query_embedding,
            n_results=min(20, count),
        )
        vector_names = [m["name"] for m in (v_results.get("metadatas") or [[]])[0]]
        keyword_names = keyword_search(query, top_k=20)
        candidate_names = list(dict.fromkeys(vector_names + keyword_names))
        candidates = _resolve(candidate_names)

        _ensure_cross_encoder()
        if _cross_encoder and candidates and query:
            rank_pairs = []
            for t in candidates:
                fn = t["function"]
                tool_text = f"{fn['name']} {fn.get('description', '')}"
                rank_pairs.append((query, tool_text))
            scores = _cross_encoder.predict(rank_pairs)
            scored = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
            candidates = [c[0] for c in scored]

        tools = candidates[:top_k]
        if not tools:
            tools = _core_only_schemas()[:top_k]
        log_agent_event(
            logger,
            AgentLogEvent.MCP_RETRIEVE,
            mode="hybrid",
            query_hash=qhash,
            count=len(tools),
            tools=[t["function"]["name"] for t in tools[:8]],
        )
        return tools
    except Exception as exc:  # noqa: BLE001
        logger.error("ToolIndex: query failed (%s) – core fallback.", exc)
        tools = _core_only_schemas()[:top_k]
        log_agent_event(
            logger,
            AgentLogEvent.MCP_RETRIEVE,
            mode="error_core_fallback",
            query_hash=qhash,
            count=len(tools),
            error=str(exc)[:200],
        )
        return tools


def merge_core_and_retrieved(
    retrieved: List[Dict[str, Any]],
    *,
    max_tools: int | None = None,
) -> List[Dict[str, Any]]:
    """Merge core allowlist with retrieved long-tail; cap for LLM."""
    from shared.core.config import settings

    cap = max_tools if max_tools is not None else settings.MCP_LLM_TOOLS_MAX
    by_name: dict[str, dict] = {}
    for t in _core_only_schemas():
        name = t.get("function", {}).get("name")
        if name:
            by_name[name] = t
    for t in retrieved:
        name = t.get("function", {}).get("name")
        if name and name not in by_name:
            by_name[name] = _strip_meta(t)
        if len(by_name) >= cap:
            break
    # Preserve core first, then retrieved order
    ordered: list[dict] = []
    seen: set[str] = set()
    for t in _core_only_schemas():
        name = t["function"]["name"]
        if name in by_name and name not in seen:
            ordered.append(by_name[name])
            seen.add(name)
        if len(ordered) >= cap:
            return ordered
    for t in retrieved:
        name = t.get("function", {}).get("name")
        if name and name not in seen and name in by_name:
            ordered.append(by_name[name])
            seen.add(name)
        if len(ordered) >= cap:
            break
    return ordered


def reindex_tool(tool_schema: Dict[str, Any]) -> None:
    _init_chroma()
    if _collection is None or _embed_model is None:
        return
    fn = tool_schema.get("function", {})
    name = fn.get("name", "")
    if not name:
        return
    description = fn.get("description", name)
    meta = tool_schema.get("_meta", {}) or {}
    path = meta.get("path", "") or meta.get("service", "")
    param_names = ", ".join(fn.get("parameters", {}).get("properties", {}).keys())
    embed_text = f"{name}: [{path}] {description}. params: {param_names}"
    embedding = _embed_model.encode([embed_text], show_progress_bar=False).tolist()
    _collection.upsert(
        documents=[embed_text],
        embeddings=embedding,
        ids=[name],
        metadatas=[{"name": name, "path": str(path), "description": description[:500]}],
    )


def _strip_meta(tool: Dict) -> Dict:
    return {k: v for k, v in tool.items() if k != "_meta"}


def tool_count() -> Optional[int]:
    if _collection is None:
        return None
    try:
        return _collection.count()
    except Exception:
        return None
