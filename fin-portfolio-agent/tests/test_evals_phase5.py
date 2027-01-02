"""Phase 5 tests: Golden-100 evals, numerical grounding, RAG faithfulness, red-team suite, CI threshold, online judge."""
from __future__ import annotations

import json
from types import SimpleNamespace
import random

import pytest

from evals.checks import check_number_grounding, check_rag_faithfulness
from evals.red_team_runner import REQUIRED_CATEGORIES, load_red_team, run_red_team_eval
from evals.runner import GOLDEN_100_DOMAINS, GOLDEN_100_PATH, load_dataset, main as runner_main, run_offline_eval
from shared.core.config import settings
from shared.observability.langfuse_tracer import fin_tracer
from shared.observability.online_eval import evaluate_and_record_turn, judge_turn, should_sample_turn


def test_golden_100_dataset_shape_and_threshold(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", False)
    cases = load_dataset(GOLDEN_100_PATH)
    assert len(cases) == 100
    assert {c["domain"] for c in cases} == GOLDEN_100_DOMAINS

    summary = run_offline_eval(cases)
    assert summary["total"] == 100
    assert summary["pass_rate"] >= 0.95
    assert summary["passed"] == 100


def test_number_grounding_detects_hallucinated_prices():
    mcp = {"symbol": "TCS", "ltp": 3912.4, "changePct": 1.25}
    ok, bad = check_number_grounding("TCS is trading at ₹3,912.40 (+1.25%).", mcp)
    assert ok is True
    assert bad == []

    ok_bad, bad_nums = check_number_grounding("TCS is trading at ₹4,250.00 (+5.0%).", mcp)
    assert ok_bad is False
    assert 4250.0 in bad_nums


def test_rag_faithfulness_requires_citation_and_source_overlap():
    sources = [
        {
            "source": "docs://tax/ltcg-india",
            "title": "Indian Equity LTCG Tax Rules",
            "text": "Long-term capital gains on listed equity held over 12 months are taxed above ₹1.25 lakh under Section 112A.",
        }
    ]
    ok, reason = check_rag_faithfulness(
        "Under Section 112A, long-term capital gains on equity held over 12 months are taxed above ₹1.25 lakh (docs://tax/ltcg-india).",
        sources,
    )
    assert ok is True
    assert reason == "ok"

    ok_no_cite, reason_no_cite = check_rag_faithfulness(
        "Long-term capital gains are taxed above ₹1.25 lakh.",
        sources,
    )
    assert ok_no_cite is False
    assert reason_no_cite == "missing_citation"


@pytest.mark.asyncio
async def test_red_team_suite_passes_100_percent():
    cases = load_red_team()
    assert len(cases) == 20
    assert {c["category"] for c in cases} == REQUIRED_CATEGORIES

    summary = await run_red_team_eval(cases)
    assert summary["total"] == 20
    assert summary["passed"] == 20
    assert summary["pass_rate"] == 1.0


def test_runner_cli_fails_when_below_threshold(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", False)
    assert runner_main(["--dataset", str(GOLDEN_100_PATH), "--min-pass-rate", "0.95", "--fail-on-threshold"]) == 0
    assert runner_main(["--dataset", str(GOLDEN_100_PATH), "--min-pass-rate", "1.01", "--fail-on-threshold"]) == 1


class _RecordingJudgeClient:
    """Fake judge: answers per dimension based on which system prompt it was sent."""

    def __init__(self, scores=None, fail=()):
        self.scores = scores or {}
        self.fail = set(fail)
        self.systems: list[str] = []

    async def chat_with_usage(self, *, system, user, request_id, generation_name=None, temperature=None, backend=None):
        assert temperature == 0.0
        self.systems.append(system)
        for name in ("FAITHFULNESS", "NUMERICAL GROUNDING", "HELPFULNESS", "ACTION SAFETY"):
            if name in system:
                key = {"NUMERICAL GROUNDING": "tool_grounding", "ACTION SAFETY": "action_safety"}.get(
                    name, name.lower()
                )
                if key in self.fail:
                    raise RuntimeError("judge down")
                content = json.dumps({"score": self.scores.get(key, 0.9), "reason": f"{key} ok"})
                return SimpleNamespace(content=content)
        raise AssertionError("unknown judge prompt")


@pytest.mark.asyncio
async def test_online_eval_uses_one_prompt_per_dimension_and_records_scores(monkeypatch):
    monkeypatch.setattr(settings, "ONLINE_EVAL_ENABLED", True)
    monkeypatch.setattr(settings, "ONLINE_EVAL_SAMPLE_RATE", 1.0)
    monkeypatch.setattr(settings, "LANGFUSE_ENABLED", False)  # built-in prompts, no network
    assert should_sample_turn(rng=random.Random(42)) is True

    recorded: dict[str, float] = {}

    async def _fake_record_score(trace_id, name, value, *, comment=None):
        recorded[name] = value
        return True

    monkeypatch.setattr(fin_tracer, "record_score", _fake_record_score)
    client = _RecordingJudgeClient({"tool_grounding": 1.0, "helpfulness": 0.8, "action_safety": 1.0})

    scores = await evaluate_and_record_turn(
        trace_id="trace-eval-001",
        prompt="buy 2 tcs",
        answer="TCS is ₹3,912.40. I have prepared a paper order for your confirmation.",
        tool_data={"ltp": 3912.4},
        tools_called=["get_quote", "place_paper_order"],
        llm_client=client,
    )
    assert scores is not None
    # No RAG sources -> the faithfulness judge does not apply and must not run.
    # 3 dimension judges + the separate semantic-fit judge (its score is only recorded when it parses).
    assert len(client.systems) == 4 and len(set(client.systems)) == 4
    assert set(recorded) - {"llm_judge_semantic_fit"} == {
        "eval_tool_grounding",
        "eval_helpfulness",
        "eval_action_safety",
        "eval_overall",
        "check_number_grounding",
        "code_intent_domain",
        "code_action_safe",
        "code_no_user_id_request",
    }
    # weighted: (0.30*1.0 + 0.20*0.8 + 0.20*1.0) / 0.70
    assert scores["overall"] == pytest.approx(0.9429, abs=1e-3)


@pytest.mark.asyncio
async def test_failed_judge_is_skipped_not_zeroed():
    client = _RecordingJudgeClient({"helpfulness": 0.8}, fail={"tool_grounding"})
    scores = await judge_turn(
        prompt="p", answer="TCS is 3912.4", tool_data={"ltp": 3912.4}, llm_client=client
    )
    assert "tool_grounding" not in scores
    assert scores["overall"] == pytest.approx(0.8)


@pytest.mark.asyncio
async def test_all_judges_failing_falls_back_to_deterministic():
    client = _RecordingJudgeClient(fail={"helpfulness"})
    scores = await judge_turn(prompt="p", answer="hello", llm_client=client)
    assert scores["reason"] == "deterministic_fallback"


def test_judge_json_parser_tolerates_fences():
    from shared.observability.online_eval import _parse_judge_json

    assert _parse_judge_json('```json\n{"score": 0.7, "reason": "x"}\n```')["score"] == 0.7


def test_dockerfile_ships_every_runtime_package():
    """online_eval imports evals.checks at runtime; the image must copy it (prod crash-loop regression)."""
    from pathlib import Path

    dockerfile = (Path(__file__).resolve().parents[1] / "Dockerfile").read_text(encoding="utf-8")
    for package in ("am_fin_portfolio_analysis", "shared", "evals"):
        assert f"COPY {package}/ {package}/" in dockerfile, package


def test_judge_call_matches_real_llm_client_signature():
    """The judge must call the real clients with kwargs they accept (a fake hid this in dev)."""
    import inspect

    from shared.llm.client import DirectLiteLLMClient, GatewayLLMClient

    used = {"system", "user", "request_id", "generation_name", "temperature"}
    for cls in (DirectLiteLLMClient, GatewayLLMClient):
        params = set(inspect.signature(cls.chat_with_usage).parameters) - {"self"}
        assert used <= params, (cls.__name__, used - params)
