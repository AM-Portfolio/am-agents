"""Sequential workflows: match, field maps, write-gate skip, synthesize."""
from __future__ import annotations

import json

import pytest

from shared.agents.workflows import (
    match_workflow,
    parse_paper_trade_intent,
    path_get,
    path_get_from_tool_data,
    run_workflow,
    synthesize_workflow_answer,
)
from shared.mcp_ext.tools import register_mcp_tools
from shared.tools.registry import _TOOL_IMPL


def test_path_get_dotted_index():
    data = {"gainers": [{"symbol": "TCS"}, {"symbol": "INFY"}]}
    assert path_get(data, "gainers[0].symbol") == "TCS"
    assert path_get(data, "gainers[1].symbol") == "INFY"


def test_path_get_from_tool_data():
    tool_data = {"get_market_movers": {"gainers": [{"symbol": "RELIANCE"}]}}
    assert (
        path_get_from_tool_data(tool_data, "get_market_movers.gainers[0].symbol")
        == "RELIANCE"
    )


def test_match_suggest_basket():
    hit = match_workflow("Please suggest basket from gainers")
    assert hit is not None
    assert hit[0] == "suggest_basket_from_gainers"
    tools = [s.tool for s in hit[1]]
    assert "get_market_movers" in tools
    assert "create_basket" in tools


def test_match_paper_preview():
    hit = match_workflow("paper trade preview RELIANCE buy 10")
    assert hit is not None
    assert hit[0] == "paper_trade_preview"
    assert hit[1][0].tool == "get_stock_quote"
    assert hit[1][0].args.get("symbol") == "RELIANCE"


def test_match_place_confirm_includes_place_step():
    hit = match_workflow("confirm place paper order TCS buy 5")
    assert hit is not None
    tools = [s.tool for s in hit[1]]
    assert "get_stock_quote" in tools
    assert "place_order" in tools


def test_match_none():
    assert match_workflow("what is the weather") is None


def test_parse_paper_trade_intent():
    intent = parse_paper_trade_intent("paper trade preview INFY sell 3 shares")
    assert intent["symbol"] == "INFY"
    assert intent["side"] == "sell"
    assert intent["qty"] == 3.0


@pytest.mark.asyncio
async def test_run_basket_workflow_skips_writes(monkeypatch):
    register_mcp_tools(override=True)
    monkeypatch.setattr(
        "shared.core.config.settings.AI_WRITE_TOOLS_ENABLED",
        False,
    )

    async def fake_execute(name: str, args: dict) -> str:
        if name == "get_market_movers":
            return json.dumps(
                {
                    "gainers": [
                        {"symbol": "TCS"},
                        {"symbol": "INFY"},
                        {"symbol": "HDFCBANK"},
                    ]
                }
            )
        if name == "get_stock_quote":
            return json.dumps({"symbol": args.get("symbol"), "ltp": 100})
        return json.dumps({"ok": True, "tool": name})

    monkeypatch.setattr("shared.tools.registry.execute_tool", fake_execute)
    assert "get_market_movers" in _TOOL_IMPL

    hit = match_workflow("build basket from nifty gainers")
    assert hit is not None
    workflow_id, steps = hit
    result = await run_workflow(
        workflow_id, steps, user_id="u1", user_text="build basket from nifty gainers"
    )
    assert "get_market_movers" in result["tools_called"]
    assert "get_stock_quote" in result["tools_called"]
    assert "create_basket" not in result["tools_called"]
    assert any(s.get("tool") == "create_basket" for s in result["skipped"])
    text = synthesize_workflow_answer(
        workflow_id,
        result["tool_data"],
        skipped=result["skipped"],
    )
    assert "TCS" in text or "Suggested basket" in text
    assert "app" in text.lower() or "write" in text.lower()


@pytest.mark.asyncio
async def test_run_paper_preview_no_place(monkeypatch):
    register_mcp_tools(override=True)
    monkeypatch.setattr(
        "shared.core.config.settings.AI_WRITE_TOOLS_ENABLED",
        False,
    )

    async def fake_execute(name: str, args: dict) -> str:
        return json.dumps({"symbol": args.get("symbol", "RELIANCE"), "ltp": 2500})

    monkeypatch.setattr("shared.tools.registry.execute_tool", fake_execute)
    hit = match_workflow("paper trade preview RELIANCE buy 10")
    assert hit is not None
    workflow_id, steps = hit
    result = await run_workflow(
        workflow_id,
        steps,
        user_id="u1",
        user_text="paper trade preview RELIANCE buy 10",
    )
    assert "get_stock_quote" in result["tools_called"]
    assert "place_order" not in result["tools_called"]
    text = synthesize_workflow_answer(
        workflow_id,
        result["tool_data"],
        skipped=result["skipped"],
        intent=result["intent"],
    )
    assert "preview" in text.lower()
    assert "RELIANCE" in text
