"""Unit tests for MCP product catalog filter, schemas, and retrieve merge."""
from __future__ import annotations

import pytest

from shared.mcp_ext.catalog import (
    CATALOG_SCHEMAS,
    apply_catalog_tools,
    filter_product_tools,
    is_mutating_tool,
    mcp_tool_to_openai_schema,
    schema_requires_user_id,
)
from shared.mcp_ext.tools import bind_mcp_tool_args, core_tool_schemas, register_catalog_executors
from shared.tools.registry import _TOOL_IMPL
from shared.tools.tool_index import merge_core_and_retrieved, retrieve_tools


@pytest.fixture(autouse=True)
def _clear_catalog():
    CATALOG_SCHEMAS.clear()
    yield
    CATALOG_SCHEMAS.clear()


def test_filter_product_keeps_doc_email_and_domain():
    raw = [
        {
            "name": "api_am_email_extractor_get_api_v1_brokers",
            "description": "[am-email-extractor] GET /api/v1/brokers",
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "api_am_document_processor_processDocument",
            "description": "[am-document-processor] POST /documents/process",
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "get_portfolio_summary",
            "description": "[portfolio] summary",
            "inputSchema": {
                "type": "object",
                "properties": {"userId": {"type": "string"}},
                "required": ["userId"],
            },
        },
        {
            "name": "api_am_some_other_service_foo",
            "description": "[am-other] ignore",
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "api_am_trade_management_service_deleteTradeReplay",
            "description": "[am-trade-management-service] DELETE /v1/analytics/trade-replays/{id}",
            "inputSchema": {"type": "object", "properties": {"replayId": {"type": "string"}}},
        },
    ]
    filtered = filter_product_tools(raw, allow_writes=False)
    names = {t["name"] for t in filtered}
    assert "api_am_email_extractor_get_api_v1_brokers" in names
    assert "api_am_document_processor_processDocument" in names
    assert "get_portfolio_summary" in names
    assert "api_am_some_other_service_foo" not in names
    assert "api_am_trade_management_service_deleteTradeReplay" not in names


def test_mutating_detection():
    assert is_mutating_tool(
        "api_am_trade_management_service_deleteTradeReplay",
        "DELETE /v1/x",
    )
    assert not is_mutating_tool(
        "api_am_email_extractor_get_api_v1_brokers",
        "[am-email-extractor] GET /api/v1/brokers",
    )


def test_apply_catalog_and_retrieve_long_tail(monkeypatch):
    monkeypatch.setenv("MCP_RETRIEVE_MODE", "keyword")
    from shared.core import config as config_mod

    config_mod.settings.MCP_RETRIEVE_MODE = "keyword"

    slim = [
        {
            "name": "api_am_email_extractor_get_api_v1_brokers",
            "description": "[am-email-extractor] list brokers gmail extract",
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "get_unrealised_pnl",
            "description": "[trade] unrealised pnl",
            "inputSchema": {
                "type": "object",
                "properties": {"userId": {"type": "string"}},
                "required": ["userId"],
            },
        },
    ]
    n = apply_catalog_tools(slim)
    assert n == 2
    assert "api_am_email_extractor_get_api_v1_brokers" in CATALOG_SCHEMAS

    added = register_catalog_executors()
    assert added >= 1
    assert "api_am_email_extractor_get_api_v1_brokers" in _TOOL_IMPL

    hits = retrieve_tools("gmail extract brokers", top_k=8)
    names = {t["function"]["name"] for t in hits}
    assert "api_am_email_extractor_get_api_v1_brokers" in names

    merged = merge_core_and_retrieved(hits, max_tools=20)
    merged_names = {t["function"]["name"] for t in merged}
    assert "get_portfolio_summary" in merged_names
    assert "api_am_email_extractor_get_api_v1_brokers" in merged_names
    assert len(merged) <= 20


def test_retrieve_fallback_is_core_only(monkeypatch):
    monkeypatch.setenv("MCP_RETRIEVE_MODE", "hybrid")
    from shared.core import config as config_mod

    config_mod.settings.MCP_RETRIEVE_MODE = "hybrid"
    # Force chroma init to fail path by keyword... use empty catalog + hybrid with no collection
    tools = retrieve_tools("anything", top_k=50)
    core = {t["function"]["name"] for t in core_tool_schemas()}
    names = {t["function"]["name"] for t in tools}
    assert names <= core or names.issubset(core) or all(n in core for n in names)
    assert len(tools) <= len(core)


def test_schema_requires_user_id_and_bind(monkeypatch):
    assert schema_requires_user_id(
        {"type": "object", "properties": {"userId": {"type": "string"}}, "required": ["userId"]}
    )
    apply_catalog_tools(
        [
            {
                "name": "get_unrealised_pnl",
                "description": "[trade] pnl",
                "inputSchema": {
                    "type": "object",
                    "properties": {"userId": {"type": "string"}},
                    "required": ["userId"],
                },
            }
        ]
    )
    monkeypatch.setattr(
        "shared.mcp_ext.tools.bound_mcp_user_id",
        lambda: "user-abc",
    )
    args = bind_mcp_tool_args("get_unrealised_pnl", "get_unrealised_pnl", {})
    assert args.get("userId") == "user-abc"


def test_openai_schema_shape():
    schema = mcp_tool_to_openai_schema(
        {
            "name": "get_stock_quote",
            "description": "[market] quote",
            "inputSchema": {"type": "object", "properties": {"symbol": {"type": "string"}}},
        }
    )
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "get_stock_quote"
    assert "symbol" in schema["function"]["parameters"]["properties"]
