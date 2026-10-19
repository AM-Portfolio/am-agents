"""Playbook matching and fan-out."""
from __future__ import annotations

import asyncio
import json

import pytest

from shared.agents.playbooks import (
    match_playbook,
    run_playbook,
    synthesize_playbook_answer,
)
from shared.mcp_ext.tools import register_mcp_tools
from shared.tools.registry import _TOOL_IMPL


def test_match_portfolio_overview():
    hit = match_playbook("Show me a portfolio overview please")
    assert hit is not None
    assert hit[0] == "portfolio_overview"
    assert "get_portfolio_summary" in hit[1]


def test_match_trading_snapshot():
    hit = match_playbook("trading snapshot for today")
    assert hit is not None
    assert hit[0] == "trading_snapshot"


def test_match_none():
    assert match_playbook("what is the weather") is None


def test_match_market_pulse():
    hit = match_playbook("Show me the market pulse")
    assert hit is not None
    assert hit[0] == "market_pulse"
    assert "get_indices_data" in hit[1]
    assert "get_market_movers" in hit[1]


def test_match_my_performance():
    hit = match_playbook("how am I doing today")
    assert hit is not None
    assert hit[0] == "my_performance"


def test_match_allocation_view():
    hit = match_playbook("allocation view please")
    assert hit is not None
    assert hit[0] == "allocation_view"
    assert "get_sector_allocation" in hit[1]


@pytest.mark.asyncio
async def test_run_playbook_parallel_gather(monkeypatch):
    register_mcp_tools(override=True)
    calls: list[str] = []

    async def fake_execute(name: str, args: dict) -> str:
        calls.append(name)
        return json.dumps({"ok": True, "tool": name, "args": args})

    monkeypatch.setattr(
        "shared.tools.registry.execute_tool",
        fake_execute,
    )
    # Ensure tools exist in _TOOL_IMPL
    for n in ("get_portfolio_summary", "get_holdings_list", "get_sector_allocation"):
        assert n in _TOOL_IMPL

    result = await run_playbook(
        "portfolio_overview",
        ["get_portfolio_summary", "get_holdings_list", "get_sector_allocation"],
        user_id="u1",
    )
    assert set(calls) == {
        "get_portfolio_summary",
        "get_holdings_list",
        "get_sector_allocation",
    }
    assert len(result["tool_data"]) == 3
    text = synthesize_playbook_answer("portfolio_overview", result["tool_data"])
    assert "portfolio overview" in text.lower()
