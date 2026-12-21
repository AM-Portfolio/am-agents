"""Tests for Phase 2b (Market waves M1-M4 + prod tool retrieval + prompt rule 9) and Phase 3.4-3.8 (Write tools + JWT sub + Helm per-env flags)."""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import pytest
import yaml

from shared.context.request_context import auth_token_var, user_id_var
from shared.core.config import settings
from shared.mcp_ext.tools import (
    _BIND_USERID_TOOLS,
    _MUTATE_TOOLS,
    _READ_TOOLS,
    MCP_CATALOG_READ_TOOLS,
    bind_mcp_tool_args,
    mcp_agent_tool_allowlist,
    register_mcp_tools,
)
from shared.prompts.system import get_system_prompt
from shared.tools.tool_index import retrieve_tools

ROOT = Path(__file__).resolve().parent.parent
MARKET_2B_EVAL = ROOT / "evals" / "market_2b_eval.json"
SYMBOL_PATTERN = re.compile(r"^[A-Za-z0-9._&\- ]{1,40}$")


def _jwt_with_sub(sub: str) -> str:
    h = base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode()).decode().rstrip("=")
    p = base64.urlsafe_b64encode(json.dumps({"sub": sub}).encode()).decode().rstrip("=")
    return f"Bearer {h}.{p}.sig"


def test_phase2b_58_read_tools_wired_and_aligned():
    read_names = {name for name, _, _ in _READ_TOOLS}
    assert len(read_names) == 58
    for name in read_names:
        mcp_name = "get_holdings" if name == "get_holdings_list" else name
        assert mcp_name in MCP_CATALOG_READ_TOOLS, f"{name} missing from MCP_CATALOG_READ_TOOLS"


def test_phase2b_eval_prompts_and_bad_symbol_cases_for_all_25_tools():
    data = json.loads(MARKET_2B_EVAL.read_text(encoding="utf-8"))
    entries = data["tools"]
    assert len(entries) == 25
    read_names = {name for name, _, _ in _READ_TOOLS}
    for entry in entries:
        assert entry["tool"] in read_names
        assert entry["prompt"].strip()
        if entry["bad_symbol"] is not None:
            assert not SYMBOL_PATTERN.match(entry["bad_symbol"]), (
                f"bad_symbol {entry['bad_symbol']!r} should be rejected by MarketExtendedTools"
            )
    # Confirm futures gap is explicitly logged (2b.1)
    fut = next(e for e in entries if e["tool"] == "get_futures_quote")
    assert "route_gap" in fut and "/v1/market-data/quotes" in fut["route_gap"]


def test_prod_tool_retrieval_caps_to_10_tools_without_chromadb(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", False)
    register_mcp_tools()

    # Force ChromaDB unavailable (simulating slim prod image)
    import shared.tools.tool_index as ti
    monkeypatch.setattr(ti, "_collection", None)
    monkeypatch.setattr(ti, "_embed_model", None)
    monkeypatch.setattr(ti, "_init", lambda: None)

    for query, expected_tool in [
        ("Show NIFTY option chain strikes and IV", "get_option_chain"),
        ("What are the P/E and ROE financial ratios for TCS?", "get_financial_ratios"),
        ("Show today's FII and DII flows", "get_fii_dii_flows"),
        ("Calculate brokerage and STT charges", "calculate_brokerage"),
        ("Show my trading journal mistakes", "get_mistake_summary"),
        ("List upcoming Indian IPOs", "get_ipo_list"),
    ]:
        selected = retrieve_tools(query, top_k=10)
        assert len(selected) <= 10
        names = [t["function"]["name"] for t in selected]
        assert expected_tool in names, f"{expected_tool} not in top-10 for {query!r}: {names}"


def test_phase3_write_tools_exist_bind_jwt_sub_and_never_expose_delete_portfolio(monkeypatch):
    mutate_names = {name for name, _, _ in _MUTATE_TOOLS}
    expected_writes = {
        # T1: Watchlist, Journal, Paper
        "create_watchlist",
        "add_watchlist_item",
        "remove_watchlist_item",
        "create_journal_entry",
        "update_journal_entry",
        "place_paper_order",
        # T2: Portfolio Edit (NO delete_portfolio) + Basket Drafts
        "rename_portfolio",
        "add_portfolio_holding",
        "update_portfolio_holding",
        "remove_portfolio_holding",
        "create_basket_draft",
        "update_basket_draft",
        # T3: Orders + Create Portfolio from Basket
        "place_order",
        "modify_order",
        "cancel_order",
        "create_portfolio_from_basket",
    }
    assert expected_writes.issubset(mutate_names)
    assert "delete_portfolio" not in mutate_names
    assert "delete_watchlist" not in mutate_names

    # Off by default in allowlist when flag is false
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", False)
    assert not (expected_writes & mcp_agent_tool_allowlist())

    # On when flag is true, and EVERY write tool overwrites spoofed userId with JWT sub (Phase 3.7)
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    allowlist = mcp_agent_tool_allowlist()
    assert expected_writes.issubset(allowlist)
    assert "delete_portfolio" not in allowlist

    tok_auth = auth_token_var.set(_jwt_with_sub("jwt-owner-777"))
    tok_uid = user_id_var.set("stale-context-user")
    try:
        for tool in expected_writes:
            assert tool in _BIND_USERID_TOOLS, f"{tool} missing from _BIND_USERID_TOOLS"
            bound = bind_mcp_tool_args(tool, tool, {"userId": "attacker-spoofed"})
            assert bound["userId"] == "jwt-owner-777"
    finally:
        auth_token_var.reset(tok_auth)
        user_id_var.reset(tok_uid)


def test_phase3_8_helm_per_env_write_rollout():
    dev = yaml.safe_load((ROOT / "helm" / "values.dev.yaml").read_text(encoding="utf-8"))
    preprod = yaml.safe_load((ROOT / "helm" / "values.preprod.yaml").read_text(encoding="utf-8"))
    prod = yaml.safe_load((ROOT / "helm" / "values.prod.yaml").read_text(encoding="utf-8"))

    assert str(dev["env"]["AI_WRITE_TOOLS_ENABLED"]).lower() == "true"
    assert str(preprod["env"]["AI_WRITE_TOOLS_ENABLED"]).lower() == "false"
    assert str(prod["env"]["AI_WRITE_TOOLS_ENABLED"]).lower() == "false"


def test_prompt_rule_9_as_of_and_no_buy_sell_advice():
    prompt = get_system_prompt(enable_portfolio=True)
    assert "asOf" in prompt
    assert "NEVER give buy, sell, or target-price advice" in prompt
