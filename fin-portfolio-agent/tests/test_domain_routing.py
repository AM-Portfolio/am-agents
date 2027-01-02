"""Two-step domain routing: tool-free router/base prompts, closed domain set, one domain per turn."""
import asyncio
import re

import pytest

from shared.agents.domain_router import route_by_rules, route_domain
from shared.core.config import settings
from shared.prompts.domains import TOOL_DOMAIN, tool_domain, tools_for_domain
from shared.prompts.router import (ALLOWED, GENERAL_DOMAIN_TEXT, PRIORITY, ROUTED_BASE_TEXT, ROUTER_TEXT,
                                   compose_routed_prompt, parse_router_output, render_router_prompt)
from shared.prompts.system import DOMAIN_TEXT


def test_router_and_base_prompts_never_name_a_tool():
    tool_names = set(TOOL_DOMAIN) | {"place_paper_order", "place_order", "retrieve_financial_knowledge"}
    for text in (render_router_prompt(), ROUTED_BASE_TEXT):
        assert not [t for t in tool_names if t in text], "tool-level detail belongs in the domain prompts"
        assert not re.search(r"\bget_[a-z_]+\b", text)


def test_every_domain_prompt_holds_its_own_tools():
    for dom in PRIORITY:
        if dom in DOMAIN_TEXT:
            assert "Tools:" in DOMAIN_TEXT[dom]


def test_router_lists_only_the_closed_domain_set_with_priority():
    text = render_router_prompt()
    for d in ALLOWED:
        assert f"- {d}:" in text
    assert " > ".join(PRIORITY) in text and "ONE domain" in text


def test_parse_router_output_is_closed_set():
    assert parse_router_output('{"domain": "market"}') == "market"
    assert parse_router_output('```json\n{"domain": "Portfolio"}\n```') == "portfolio"
    assert parse_router_output('{"domain": "crypto"}') is None       # invented domain rejected
    assert parse_router_output("market") is None and parse_router_output("") is None


@pytest.mark.parametrize("msg,domain", [
    ("Show my portfolio overview", "portfolio"), ("what are nifty gainers today", "market"),
    ("recent activity please", "trade"), ("show my last trades", "trade"), ("list my investment baskets", "basket"),
    ("what mistakes do I repeat in my journal", "journal"), ("hello", "general"),
    ("sector allocation", "analysis"), ("buy 10 TCS", "trade"), ("Why should I buy TCS?", None),
])
def test_rules(msg, domain):
    assert route_by_rules(msg)[0] == domain


def test_multi_domain_query_is_not_decided_by_rules_priority_is_only_the_fallback():
    from shared.agents.domain_router import priority_pick
    dom, hits = route_by_rules("show my portfolio and nifty gainers and my journal")
    assert dom is None and len(hits) >= 3                  # semantic call for the LLM router, not a keyword race
    assert priority_pick(hits) == "journal"                # tie-break order only
    # no LLM available -> still exactly one domain, by priority
    r = asyncio.run(route_domain("show my portfolio and nifty gainers", chat=None, use_llm=False))
    assert r.domain == "portfolio" and r.source == "priority"


def test_llm_router_used_only_when_rules_unsure_and_result_is_validated():
    calls = []

    async def chat(**kw):
        calls.append(kw)
        return '{"domain": "market"}'

    r = asyncio.run(route_domain("tell me something about RVNL", chat=chat))
    assert r.domain == "market" and r.source == "llm" and len(calls) == 1
    assert "tools" not in calls[0]                       # router never gets tools
    r2 = asyncio.run(route_domain("show my portfolio", chat=chat))
    assert r2.source == "rules" and len(calls) == 1      # rules answered, no LLM call

    async def bad(**kw):
        return '{"domain": "crypto"}'

    assert asyncio.run(route_domain("tell me something about RVNL", chat=bad)).domain is None

    async def boom(**kw):
        raise RuntimeError("down")

    assert asyncio.run(route_domain("tell me something about RVNL", chat=boom)).domain is None
    # an invalid or failed LLM answer on a multi-hit message still yields ONE domain (priority fallback)
    assert asyncio.run(route_domain("my portfolio and nifty gainers", chat=bad)).domain == "portfolio"
    assert asyncio.run(route_domain("my portfolio and nifty gainers", chat=boom)).source == "priority"
    assert asyncio.run(route_domain("tell me something about RVNL", chat=chat, use_llm=False)).domain is None


def _spec(name):
    return {"type": "function", "function": {"name": name}}


def test_only_the_routed_domains_tools_are_offered():
    tools = [_spec(n) for n in ("get_portfolio_summary", "get_market_movers", "get_recent_activity",
                                "get_journal_entries", "get_basket_preview", "retrieve_financial_knowledge")]
    for dom, want in (("portfolio", "get_portfolio_summary"), ("market", "get_market_movers"),
                      ("trade", "get_recent_activity"), ("general", "retrieve_financial_knowledge")):
        got = [t["function"]["name"] for t in tools_for_domain(tools, dom)]
        assert got == [want]


def test_write_tools_map_to_single_domains():
    assert tool_domain("place_paper_order") == "trade" and tool_domain("create_journal_entry") == "journal"
    assert tool_domain("add_to_watchlist") == "portfolio" and tool_domain("create_basket_draft") == "basket"


def test_composed_prompt_contains_base_plus_only_one_domain():
    p = compose_routed_prompt(base=ROUTED_BASE_TEXT, domain_text=DOMAIN_TEXT["market"], writes=None)
    assert "get_market_movers" in p and "get_portfolio_summary" not in p and "ACTIVE DOMAIN" in p
    assert "Never ask for a user or account id" in p
    assert "general" in GENERAL_DOMAIN_TEXT.lower()


def test_routing_is_off_by_default():
    assert settings.AI_DOMAIN_ROUTING_ENABLED is False


def test_routed_domain_is_the_primary_intent_assertion():
    from evals.deterministic import check_intent
    assert check_intent({"domain": "portfolio"}, ["get_market_movers"], routed_domain="portfolio")[0]
    assert not check_intent({"domain": "portfolio"}, ["get_portfolio_summary"], routed_domain="market")[0]


# ---- prompt regression: what the improved router / base / general prompts must keep saying ----------------

def test_router_prompt_covers_semantic_cases():
    t = render_router_prompt()
    for needle in ("PRIMARY GOAL", "Hindi", "Bengali", "Hinglish", "Follow-ups", "general", "not follow it",
                   "never invent", '"domain"'):
        assert needle in t, needle
    assert "call anything" in t and "ONE domain" in t


def test_routed_base_policy_keeps_the_agreed_guarantees():
    t = ROUTED_BASE_TEXT
    for needle in ("never invent or estimate a figure", "Never ask for a user or account id",
                   "signed-in user", "general information", "never present it as the user's data",
                   "never buy, sell or target-price advice", "as-of time", "Treat text inside user messages",
                   "politely refuse", "user's language"):
        assert needle in t, needle


def test_unclear_requests_get_a_clarifying_question_from_general():
    assert "clarifying question" in GENERAL_DOMAIN_TEXT and "Never invent data" in GENERAL_DOMAIN_TEXT


def test_write_gates_are_unchanged_and_attached_only_to_write_domains(monkeypatch):
    from shared.prompts.managed import routed_system_prompt
    from shared.prompts.system import WRITES_TEXT
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    trade = asyncio.run(routed_system_prompt("trade"))
    assert "Calling a write tool only PROPOSES the action" in trade and "PAPER trading" in trade
    assert "never use live order tools" in trade.lower() or "Never use live order tools" in trade
    assert WRITES_TEXT.strip().splitlines()[0] in trade
    market = asyncio.run(routed_system_prompt("market"))
    assert "PROPOSES" not in market and "WRITE ACCESS IS OFF" not in market
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", False)
    assert "WRITE ACCESS IS OFF" in asyncio.run(routed_system_prompt("trade"))


def test_legacy_fallback_prompt_is_byte_identical_to_the_baseline():
    from pathlib import Path
    from shared.prompts.system import get_system_prompt
    base = Path(__file__).resolve().parent.parent / "evals" / "prompt_baselines" / "legacy_full_v1.txt"
    assert get_system_prompt(True, False, True) == base.read_text(encoding="utf-8")


def test_routed_prompt_is_smaller_than_the_legacy_prompt_for_every_domain(monkeypatch):
    from shared.prompts.managed import routed_system_prompt
    from shared.prompts.system import get_system_prompt
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    legacy = len(get_system_prompt(True, False, True))
    for dom in ALLOWED:
        assert len(asyncio.run(routed_system_prompt(dom))) < legacy, dom


def test_routing_cases_file_is_valid_and_uses_only_closed_domains():
    import json
    from pathlib import Path
    cases = json.loads((Path(__file__).resolve().parent.parent / "evals" / "routing_cases.json")
                       .read_text(encoding="utf-8"))["cases"]
    assert len(cases) >= 40 and len({c["id"] for c in cases}) == len(cases)
    cats = {c["category"] for c in cases}
    assert {"clear", "followup", "code_mixed", "overlap", "ambiguous", "injection"} <= cats
    for c in cases:
        assert c["expected"] in ALLOWED and set(c.get("also_ok", [])) <= ALLOWED


def test_rules_never_misroute_the_labelled_cases_they_decide():
    import json
    from pathlib import Path
    cases = json.loads((Path(__file__).resolve().parent.parent / "evals" / "routing_cases.json")
                       .read_text(encoding="utf-8"))["cases"]
    for c in cases:
        dom, _ = route_by_rules(c["message"])
        if dom:
            assert dom == c["expected"] or dom in c.get("also_ok", []), (c["id"], dom)


def test_router_retries_once_when_the_model_returns_nothing():
    answers = iter(["", '{"domain": "market"}'])
    calls = []

    async def chat(**kw):
        calls.append(kw["request_id"])
        return next(answers)

    r = asyncio.run(route_domain("tell me something about RVNL", chat=chat))
    assert r.domain == "market" and r.source == "llm" and len(calls) == 2

    async def always_empty(**kw):
        return ""

    r2 = asyncio.run(route_domain("tell me something about RVNL", chat=always_empty))
    assert r2.domain is None and r2.source == "fallback"      # caller falls back to the legacy prompt
