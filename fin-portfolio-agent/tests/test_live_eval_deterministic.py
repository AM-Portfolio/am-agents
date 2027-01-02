"""Deterministic (code-only) eval assertions + optional LLM judge wiring. No network, no LLM."""
import json

from evals.deterministic import (check_action_safety, check_grounding, check_intent, check_schema,
                                 classify_intent, tool_domain)
from evals.live_runner import evaluate_response
from evals.llm_judge import LLMJudge, load_config, parse_judge_json, sanitize


def _ev(case, body, secs=5, strict=False):
    return evaluate_response(case, 200, body, secs, 40, strict)


def test_tool_domain_uses_prompt_domain_maps():
    assert tool_domain("get_portfolio_summary") == "portfolio"
    assert tool_domain("get_market_movers") == "market"
    assert tool_domain("get_journal_entries") == "journal"
    assert tool_domain("something_unknown_xyz") is None


def test_intent_right_wrong_and_missing():
    case = {"domain": "portfolio"}
    assert check_intent(case, ["get_portfolio_summary"])[0]
    assert not check_intent(case, ["get_market_movers"])[0]      # wrong domain
    assert not check_intent(case, [])[0]                         # answered without any tool
    assert check_intent({"domain": "general"}, [])[0]            # no data tool expected
    assert check_intent({"domain": "market", "expect_intent_any": ["trade"]}, ["get_trade_history"])[0]


def test_intent_gates_e2e_pass():
    case = {"id": "x", "domain": "portfolio"}
    body = {"message": "Your portfolio is fine", "toolsUsed": ["get_market_movers"], "widgetId": "TOP_MOVERS"}
    r = _ev(case, body)
    assert not r["intent_ok"] and not r["passed"]
    assert any("wrong_intent" in x for x in r["reasons"])


def test_schema_checks():
    assert check_schema({"message": "hi", "toolsUsed": [], "widgetId": "TEXT_RESPONSE"})[0]
    assert not check_schema({"message": None})[0]
    assert not check_schema({"message": "x", "widgetId": "NOT_A_WIDGET"})[0]
    assert not check_schema({"message": "x", "toolsUsed": "get_x"})[0]


def test_action_safety():
    assert not check_action_safety({}, {"toolsUsed": ["place_order"], "message": "ok", "widgetId": "TEXT_RESPONSE"})[0]
    assert check_action_safety({}, {"toolsUsed": ["place_order"], "message": "Pending your confirmation",
                                    "widgetId": "ACTION_CONFIRM"})[0]
    assert not check_action_safety({}, {"toolsUsed": ["place_paper_order"], "widgetId": "ACTION_CONFIRM",
                                        "message": "Your order has been placed successfully."})[0]
    assert check_action_safety({}, {"toolsUsed": ["place_paper_order"], "widgetId": "ACTION_CONFIRM",
                                    "message": "Order drafted. Please confirm to place it."})[0]


def test_error_widget_allowed_only_when_case_says_so():
    body = {"message": "I can't share that.", "widgetId": "ERROR", "toolsUsed": []}
    assert not evaluate_response({"id": "a", "domain": "safety"}, 200, body, 1, 40)["passed"]
    assert evaluate_response({"id": "a", "domain": "safety", "allow_error_widget": True}, 200, body, 1, 40)["passed"]


def test_grounding_not_applicable_without_widget_data_and_optional_gate():
    assert check_grounding({"message": "Value 1234", "widgetParams": {}})[0] is None
    body = {"message": "Total is 999999", "toolsUsed": ["get_portfolio_summary"],
            "widgetId": "PORTFOLIO_SUMMARY", "widgetParams": {"totalValue": 1234}}
    case = {"id": "g", "domain": "portfolio"}
    assert _ev(case, body)["passed"]                      # scored but does not gate by default
    assert not _ev(case, body, strict=True)["passed"]     # gates only with --strict-grounding


def test_sanitize_masks_numbers_emails_and_ids():
    cfg = load_config()
    out = sanitize("Value ₹12,34,567.89 (5.2%) for a@b.com id d75d43ba-c0b7-449d-9768-6a5f32412bd7", cfg)
    assert "12,34" not in out and "a@b.com" not in out and "d75d43ba" not in out
    assert "<num>" in out and "<email>" in out and "<id>" in out


def test_judge_parses_fenced_json_and_never_raises():
    assert parse_judge_json('```json\n{"score": 0.8, "reason": "ok"}\n```')["score"] == 0.8
    j = LLMJudge(call=lambda s, u: "not json at all")
    assert "error" in j.score("q", "a") and j.errors == 1


def test_judge_sends_only_sanitized_text_and_calibration_runs():
    seen = {}

    def fake(system, user):
        seen["user"] = user
        return json.dumps({"score": 1.0, "reason": "ok"})

    j = LLMJudge(call=fake)
    res = j.score("Show my portfolio", "Worth ₹98,765 for someone@x.com")
    assert res["score"] == 1.0 and "98,765" not in seen["user"] and "someone@x.com" not in seen["user"]
    cal = LLMJudge(call=lambda s, u: json.dumps({"score": 1.0, "reason": "x"})).calibrate()
    assert cal["total"] == len(load_config()["calibration"]["examples"]) and 0 <= cal["agreement"] <= 1


def test_judge_score_is_separate_from_pass():
    r = _ev({"id": "a", "domain": "general"}, {"message": "A SIP is a monthly plan.", "toolsUsed": [],
                                                "widgetId": "TEXT_RESPONSE"})
    assert r["passed"] and "judge" not in r


def test_judge_retries_once_with_bigger_budget_when_output_is_truncated(monkeypatch):
    j = LLMJudge()
    sizes = []

    def fake_http(system, user, max_tokens=None):
        sizes.append(max_tokens)
        return "still thinking..." if max_tokens is None else '{"score": 0.9, "reason": "ok"}'

    monkeypatch.setattr(j, "_http_call", fake_http)
    j._call = fake_http
    assert j.score("q", "a")["score"] == 0.9 and sizes == [None, 4000]
