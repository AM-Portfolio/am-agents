"""Finance contract-pack allowlist — dig-auth packs must be filtered for Fin AI."""

from shared.mcp_ext.tools import (
    FINANCE_CONTRACT_PREFIXES,
    _READ_TOOLS,
    filter_finance_contract_tools,
    is_finance_contract_tool,
    mcp_agent_tool_allowlist,
    register_mcp_tools,
)


def test_expanded_domain_read_tools_count():
    register_mcp_tools(override=True)
    names = {name for name, _, _ in _READ_TOOLS}
    assert len(names) == 58
    assert "get_historical_data" in names
    assert "get_unrealised_pnl" in names
    assert "get_portfolio_advanced_analytics" in names
    assert "get_basket_opportunities" in names
    assert "get_journal_summary" in names
    assert names <= mcp_agent_tool_allowlist()


def test_finance_contract_prefix_keeps_portfolio_drops_qa():
    assert is_finance_contract_tool("api_am_portfolio_getHoldings")
    assert is_finance_contract_tool("api_am_market_data_getQuote")
    assert not is_finance_contract_tool("api_am_qa_agents_runSuite")
    assert not is_finance_contract_tool("api_am_identity_adminOnly")
    assert not is_finance_contract_tool("get_portfolio_summary")


def test_filter_finance_contract_tools_limit():
    tools = [
        {"name": "api_am_portfolio_a", "description": "a"},
        {"name": "api_am_qa_agents_b", "description": "b"},
        {"name": "api_am_market_data_c", "description": "c"},
        {"name": "api_am_identity_d", "description": "d"},
        {"name": "api_am_trade_management_service_e", "description": "e"},
    ]
    kept = filter_finance_contract_tools(tools, limit=2)
    assert [t["name"] for t in kept] == [
        "api_am_portfolio_a",
        "api_am_market_data_c",
    ]
    assert all(
        any(t["name"].startswith(p) for p in FINANCE_CONTRACT_PREFIXES) for t in kept
    )
