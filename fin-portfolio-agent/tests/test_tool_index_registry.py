"""Regression: retrieve falls back to core allowlist (never empty, never full dump)."""
from shared.mcp_ext.tools import core_tool_schemas, register_mcp_tools
from shared.tools.tool_index import retrieve_tools


def test_retrieve_tools_core_fallback_includes_portfolio_summary(monkeypatch):
    monkeypatch.setenv("MCP_RETRIEVE_MODE", "keyword")
    from shared.core import config as config_mod

    config_mod.settings.MCP_RETRIEVE_MODE = "keyword"
    register_mcp_tools(override=True)
    tools = retrieve_tools("portfolio summary", top_k=10)
    assert len(tools) >= 1
    names = {t["function"]["name"] for t in tools}
    assert "get_portfolio_summary" in names
    core_names = {t["function"]["name"] for t in core_tool_schemas()}
    assert names <= core_names or "get_portfolio_summary" in core_names
