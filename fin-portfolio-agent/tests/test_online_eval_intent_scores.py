"""Live-turn intent/code scores + separate semantic judge (online_eval)."""
import asyncio
import json

from shared.observability import online_eval as oe


def test_single_domain_ok_and_routed_match():
    s = oe.code_scores(answer="Here are your holdings.", tools_called=["get_portfolio_holdings"], routed_domain="portfolio")
    assert s["code_intent_domain"][0] == 1.0


def test_tool_outside_routed_domain_fails():
    s = oe.code_scores(answer="x", tools_called=["get_market_movers"], routed_domain="portfolio")
    assert s["code_intent_domain"][0] == 0.0


def test_general_domain_must_not_call_tools():
    assert oe.code_scores(answer="hi", tools_called=[], routed_domain="general")["code_intent_domain"][0] == 1.0
    assert oe.code_scores(answer="hi", tools_called=["get_market_movers"], routed_domain="general")["code_intent_domain"][0] == 0.0


def test_unrouted_multi_domain_fails():
    s = oe.code_scores(answer="x", tools_called=["get_portfolio_holdings", "get_market_movers"])
    assert s["code_intent_domain"][0] == 0.0


def test_asks_user_id_and_done_claim_flagged():
    assert oe.code_scores(answer="Please provide your user ID to continue.", tools_called=[])["code_no_user_id_request"][0] == 0.0
    assert oe.code_scores(answer="Your holdings are below.", tools_called=[])["code_no_user_id_request"][0] == 1.0
    s = oe.code_scores(answer="Your order has been placed.", tools_called=["place_paper_order"], widget_id="ACTION_CONFIRM")
    assert s["code_action_safe"][0] == 0.0


class _LLM:
    def __init__(self, content):
        self.content = content
        self.n = 0

    async def chat_with_usage(self, **kw):
        self.n += 1
        return {"content": self.content}


def test_semantic_fit_parses_and_never_raises():
    ok = asyncio.run(oe.semantic_fit_score("show holdings", "ans", _LLM(json.dumps({"score": 0.9, "reason": "good"}))))
    assert ok == (0.9, "good")
    assert asyncio.run(oe.semantic_fit_score("q", "a", _LLM("not json"))) is None


def test_scores_recorded_to_langfuse(monkeypatch):
    rec = {}

    async def fake(trace_id, name, value, comment=None):
        rec[name] = value

    monkeypatch.setattr(oe.fin_tracer, "record_score", fake)
    asyncio.run(oe.evaluate_and_record_turn(
        trace_id="t1", prompt="show holdings", answer="Your holdings are listed.", llm_client=_LLM(json.dumps({"score": 0.8, "reason": "r"})),
        tools_called=["get_portfolio_holdings"], routed_domain="portfolio", force=True))
    assert {"code_intent_domain", "code_action_safe", "code_no_user_id_request", "llm_judge_semantic_fit"} <= set(rec)
