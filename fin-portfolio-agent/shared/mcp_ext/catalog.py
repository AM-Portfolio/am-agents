"""
MCP product catalog sync for fin-portfolio-agent.

Pulls tools/list from am-mcp-server, filters to product services, caches to disk,
and builds CATALOG_SCHEMAS for retrieval (not dumped into TOOL_REGISTRY).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from shared.core.config import settings
from shared.observability.agent_log import log_agent_event, log_agent_warning
from shared.observability.log_events import AgentLogEvent
from shared.observability.logging_setup import get_logger

logger = get_logger("mcp.catalog")

PRODUCT_SERVICES = (
    "am-portfolio",
    "am-market-data",
    "am-news",
    "am-oms",
    "am-trade-management-service",
    "am-analysis",
    "am-document-processor",
    "am-email-extractor",
)

# Domain Java @Tool names (no api_ prefix) always eligible for product chat.
_DOMAIN_ALLOW_PREFIXES = (
    "get_",
    "search_",
    "filter_",
    "ask_",
    "calculate_",
)

# Stronger mutate signals (name substring, case-insensitive)
_MUTATE_NAME_RE = re.compile(
    r"(delete|place_order|modify_order|cancel_|create_basket|rebalance|"
    r"disconnect|remove_basket|add_basket_item)",
    re.I,
)
_MUTATE_DESC_RE = re.compile(
    r"\b(DELETE|POST\s+/|PUT\s+/|PATCH\s+/|\[mutate\]|place.?order|cancel.?order)\b",
    re.I,
)

# Status: ready | degraded | core_only
catalog_status: str = "core_only"
CATALOG_SCHEMAS: dict[str, dict[str, Any]] = {}
_catalog_meta: dict[str, Any] = {}


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def catalog_cache_path() -> Path:
    raw = (settings.MCP_CATALOG_PATH or "data/mcp-catalog.json").strip()
    path = Path(raw)
    if not path.is_absolute():
        path = _repo_root() / path
    return path


def _api_prefix(service_id: str) -> str:
    return "api_" + service_id.replace("-", "_") + "_"


def tool_service(name: str, description: str) -> str | None:
    for svc in PRODUCT_SERVICES:
        if name.startswith(_api_prefix(svc)):
            return svc
        if f"[{svc}]" in (description or ""):
            return svc
    if not name.startswith("api_"):
        # Domain tools: portfolio/market/trade helpers
        if name.startswith(_DOMAIN_ALLOW_PREFIXES) or name in {
            "ask_finance_agent",
        }:
            return "_domain"
    return None


def is_mutating_tool(name: str, description: str) -> bool:
    if _MUTATE_NAME_RE.search(name or ""):
        return True
    desc = description or ""
    if "[mutate]" in desc.lower():
        return True
    # OpenAPI-style descriptions often start with METHOD
    if re.search(r"\]\s*DELETE\s+", desc) or "DELETE /" in desc:
        return True
    if re.search(r"\b(place_order|cancel_order|create_basket)\b", desc, re.I):
        return True
    return bool(_MUTATE_DESC_RE.search(desc) and re.search(r"\bDELETE\b", desc))


def filter_product_tools(
    tools: list[dict[str, Any]], *, allow_writes: bool | None = None
) -> list[dict[str, Any]]:
    allow_writes = (
        settings.AI_WRITE_TOOLS_ENABLED if allow_writes is None else allow_writes
    )
    out: list[dict[str, Any]] = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        name = str(tool.get("name") or "")
        if not name:
            continue
        desc = str(tool.get("description") or "")
        svc = tool_service(name, desc)
        if svc is None:
            continue
        if not allow_writes and is_mutating_tool(name, desc):
            continue
        out.append(tool)
    return out


def mcp_tool_to_openai_schema(tool: dict[str, Any]) -> dict[str, Any]:
    name = str(tool.get("name") or "")
    desc = str(tool.get("description") or name)
    schema = (
        tool.get("inputSchema")
        or tool.get("input_schema")
        or {"type": "object", "properties": {}}
    )
    if not isinstance(schema, dict):
        schema = {"type": "object", "properties": {}}
    svc = tool_service(name, desc) or ""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": schema,
        },
        "_meta": {
            "service": svc,
            "source": "mcp_catalog",
        },
    }


def schema_requires_user_id(schema: dict[str, Any] | None) -> bool:
    if not isinstance(schema, dict):
        return False
    props = schema.get("properties") or {}
    if not isinstance(props, dict):
        return False
    for key in props:
        if str(key).lower() in ("userid", "user_id"):
            return True
    required = schema.get("required") or []
    return any(str(r).lower() in ("userid", "user_id") for r in required)


def load_cache() -> dict[str, Any] | None:
    path = catalog_cache_path()
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        log_agent_warning(logger, AgentLogEvent.MCP_CATALOG_SYNC, error=str(exc), phase="load_cache")
        return None
    if not isinstance(data, dict) or not isinstance(data.get("tools"), list):
        return None
    return data


def save_cache(tools: list[dict[str, Any]]) -> None:
    path = catalog_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "saved_at": int(time.time()),
        "count": len(tools),
        "services": list(PRODUCT_SERVICES),
        "tools": tools,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def apply_catalog_tools(raw_tools: list[dict[str, Any]]) -> int:
    """Filter, convert to OpenAI schemas, store in CATALOG_SCHEMAS. Returns count."""
    filtered = filter_product_tools(raw_tools)
    schemas: dict[str, dict[str, Any]] = {}
    for tool in filtered:
        schema = mcp_tool_to_openai_schema(tool)
        name = schema["function"]["name"]
        schemas[name] = schema
    CATALOG_SCHEMAS.clear()
    CATALOG_SCHEMAS.update(schemas)
    return len(schemas)


def get_catalog_status() -> str:
    return catalog_status


def get_catalog_meta() -> dict[str, Any]:
    return dict(_catalog_meta)


async def boot_mcp_catalog(*, force: bool | None = None) -> str:
    """register core MCP tools → sync catalog → executors → index. Safe if MCP down."""
    from shared.mcp_ext.tools import register_catalog_executors, register_mcp_tools
    from shared.tools.tool_index import index_all_tools

    register_mcp_tools(override=True)
    status = await sync_mcp_catalog(force=force)
    register_catalog_executors()
    indexed = index_all_tools()
    _catalog_meta["indexed"] = indexed
    log_agent_event(
        logger,
        AgentLogEvent.MCP_CATALOG_SYNC,
        phase="boot_complete",
        status=status,
        indexed=indexed,
        catalog_count=len(CATALOG_SCHEMAS),
    )
    return status


async def sync_mcp_catalog(*, force: bool | None = None) -> str:
    """
    Sync product MCP tools into CATALOG_SCHEMAS.

    Returns catalog_status: ready | degraded | core_only
    """
    global catalog_status, _catalog_meta
    t0 = time.time()
    force = settings.MCP_CATALOG_REFRESH if force is None else force

    if not (settings.MCP_BASE_URL or "").strip():
        catalog_status = "core_only"
        _catalog_meta = {"reason": "no_mcp_base_url", "count": 0}
        log_agent_event(
            logger,
            AgentLogEvent.MCP_CATALOG_SYNC,
            status=catalog_status,
            count=0,
            ms=int((time.time() - t0) * 1000),
        )
        return catalog_status

    cached = load_cache()
    now = int(time.time())
    ttl = max(60, settings.MCP_CATALOG_TTL_SECONDS)
    cache_fresh = (
        cached is not None
        and not force
        and (now - int(cached.get("saved_at") or 0)) < ttl
    )

    if cache_fresh:
        n = apply_catalog_tools(list(cached.get("tools") or []))
        catalog_status = "ready" if n else "core_only"
        _catalog_meta = {"source": "cache", "count": n, "saved_at": cached.get("saved_at")}
        log_agent_event(
            logger,
            AgentLogEvent.MCP_CATALOG_SYNC,
            status=catalog_status,
            source="cache",
            count=n,
            ms=int((time.time() - t0) * 1000),
        )
        return catalog_status

    from shared.mcp_ext.client import mcp_client

    try:
        import asyncio

        raw = await asyncio.wait_for(
            mcp_client.list_tools(),
            timeout=settings.MCP_CATALOG_SYNC_TIMEOUT_SECONDS,
        )
        if not isinstance(raw, list) or not raw:
            raise RuntimeError("empty tools/list")
        # Persist raw product-filtered list (pre OpenAI wrap) for cache reuse
        filtered = filter_product_tools(raw)
        slim = [
            {
                "name": t.get("name"),
                "description": t.get("description"),
                "inputSchema": t.get("inputSchema") or t.get("input_schema") or {},
            }
            for t in filtered
            if t.get("name")
        ]
        save_cache(slim)
        n = apply_catalog_tools(slim)
        catalog_status = "ready" if n else "core_only"
        _catalog_meta = {"source": "live", "count": n}
        log_agent_event(
            logger,
            AgentLogEvent.MCP_CATALOG_SYNC,
            status=catalog_status,
            source="live",
            count=n,
            ms=int((time.time() - t0) * 1000),
        )
        return catalog_status
    except Exception as exc:  # noqa: BLE001
        if cached and cached.get("tools"):
            n = apply_catalog_tools(list(cached["tools"]))
            catalog_status = "degraded" if n else "core_only"
            _catalog_meta = {
                "source": "stale_cache",
                "count": n,
                "error": str(exc)[:200],
            }
        else:
            catalog_status = "core_only"
            CATALOG_SCHEMAS.clear()
            _catalog_meta = {"source": "none", "count": 0, "error": str(exc)[:200]}
        log_agent_warning(
            logger,
            AgentLogEvent.MCP_CATALOG_SYNC,
            status=catalog_status,
            error=str(exc)[:300],
            count=_catalog_meta.get("count", 0),
            ms=int((time.time() - t0) * 1000),
        )
        return catalog_status
