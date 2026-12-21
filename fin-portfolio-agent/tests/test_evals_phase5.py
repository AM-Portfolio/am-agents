"""Phase 5 tests: Golden-100 evals, numerical grounding, RAG faithfulness, red-team suite, CI threshold, online judge."""
from __future__ import annotations

import json
import random

import pytest

from evals.checks import check_number_grounding, check_rag_faithfulness
from evals.red_team_runner import REQUIRED_CATEGORIES, load_red_team, run_red_team_eval
from evals.runner import GOLDEN_100_DOMAINS, GOLDEN_100_PATH, load_dataset, main as runner_main, run_offline_eval
from shared.core.config import settings
from shared.observability.langfuse_tracer import fin_tracer
from shared.observability.online_eval import evaluate_and_record_turn, should_sample_turn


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


@pytest.mark.asyncio
async def test_online_eval_llm_judge_emits_langfuse_scores(monkeypatch):
    monkeypatch.setattr(settings, "ONLINE_EVAL_ENABLED", True)
    monkeypatch.setattr(settings, "ONLINE_EVAL_SAMPLE_RATE", 1.0)
    assert should_sample_turn(rng=random.Random(42)) is True

    recorded: list[tuple[str, str, float]] = []

    async def _fake_record_score(trace_id, name, value, *, comment=None):
        recorded.append((trace_id, name, value))
        return True

    class _FakeJudgeClient:
        async def chat(self, messages, tools=None, task_type=None):
            assert task_type == "eval_judge"
            return {
                "content": json.dumps(
                    {
                        "faithfulness": 0.95,
                        "tool_grounding": 1.0,
                        "helpfulness": 0.9,
                        "reason": "Accurate and well-cited.",
                    }
                )
            }

    monkeypatch.setattr(fin_tracer, "record_score", _fake_record_score)

    scores = await evaluate_and_record_turn(
        trace_id="trace-eval-001",
        prompt="What is TCS price?",
        answer="TCS is ₹3,912.40.",
        tool_data={"ltp": 3912.4},
        llm_client=_FakeJudgeClient(),
    )
    assert scores is not None
    assert scores["tool_grounding"] == 1.0
    assert {name for _, name, _ in recorded} == {
        "eval_faithfulness",
        "eval_tool_grounding",
        "eval_helpfulness",
        "eval_overall",
    }
