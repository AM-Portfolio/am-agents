"""Online evals: sample live turns, score with an LLM judge, and push trends to Langfuse (Phase 5.5)."""
from __future__ import annotations

import json
import logging
import random
from typing import Any

from evals.checks import check_number_grounding, check_rag_faithfulness
from shared.core.config import settings
from shared.observability.langfuse_tracer import fin_tracer

logger = logging.getLogger(__name__)

_JUDGE_SYSTEM_PROMPT = (
    "You are an impartial financial AI evaluator. Score the assistant answer on three dimensions "
    "from 0.0 to 1.0: faithfulness (matches retrieved sources/citations), tool_grounding "
    "(all numbers match tool JSON without hallucination), and helpfulness (clear, concise, en-IN INR). "
    'Respond ONLY with valid JSON: {"faithfulness": 0.0, "tool_grounding": 0.0, "helpfulness": 0.0, "reason": "..."}'
)


def should_sample_turn(
    *,
    sample_rate: float | None = None,
    rng: random.Random | None = None,
) -> bool:
    if not settings.ONLINE_EVAL_ENABLED:
        return False
    rate = settings.ONLINE_EVAL_SAMPLE_RATE if sample_rate is None else sample_rate
    if rate <= 0.0:
        return False
    if rate >= 1.0:
        return True
    r = (rng or random).random()
    return r < rate


def _clamp01(val: Any, default: float = 0.0) -> float:
    try:
        return max(0.0, min(1.0, round(float(val), 4)))
    except (TypeError, ValueError):
        return default


def _deterministic_scores(
    answer: str,
    tool_data: dict[str, Any] | None,
    rag_sources: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    tool_ok = True
    if tool_data:
        tool_ok, _ = check_number_grounding(answer, tool_data)
    rag_ok = True
    if rag_sources:
        rag_ok, _ = check_rag_faithfulness(answer, rag_sources)
    helpfulness = 1.0 if (answer or "").strip() else 0.0
    faithfulness = 1.0 if rag_ok else 0.0
    tool_grounding = 1.0 if tool_ok else 0.0
    overall = round((faithfulness + tool_grounding + helpfulness) / 3.0, 4)
    return {
        "faithfulness": faithfulness,
        "tool_grounding": tool_grounding,
        "helpfulness": helpfulness,
        "overall": overall,
        "reason": "deterministic_fallback",
    }


async def judge_turn(
    *,
    prompt: str,
    answer: str,
    tool_data: dict[str, Any] | None = None,
    rag_sources: list[dict[str, Any]] | None = None,
    llm_client: Any = None,
) -> dict[str, Any]:
    """Score a live turn via an LLM judge (falls back to deterministic checks if unavailable)."""
    if llm_client is None:
        return _deterministic_scores(answer, tool_data, rag_sources)

    user_payload = json.dumps(
        {
            "prompt": prompt,
            "answer": answer,
            "tool_data": tool_data or {},
            "rag_sources": rag_sources or [],
        },
        default=str,
    )[:6000]
    messages = [
        {"role": "system", "content": _JUDGE_SYSTEM_PROMPT},
        {"role": "user", "content": user_payload},
    ]

    try:
        raw = await llm_client.chat(messages, tools=None, task_type="eval_judge")
        content = raw.get("content", "") if isinstance(raw, dict) else str(raw or "")
        parsed = json.loads(content)
        faith = _clamp01(parsed.get("faithfulness"))
        ground = _clamp01(parsed.get("tool_grounding"))
        helpful = _clamp01(parsed.get("helpfulness"))
        overall = round((faith + ground + helpful) / 3.0, 4)
        return {
            "faithfulness": faith,
            "tool_grounding": ground,
            "helpfulness": helpful,
            "overall": overall,
            "reason": str(parsed.get("reason") or "")[:300],
        }
    except Exception as exc:
        logger.warning("Online eval LLM judge failed (%s) — using deterministic fallback", exc)
        return _deterministic_scores(answer, tool_data, rag_sources)


async def evaluate_and_record_turn(
    *,
    trace_id: str,
    prompt: str,
    answer: str,
    tool_data: dict[str, Any] | None = None,
    rag_sources: list[dict[str, Any]] | None = None,
    llm_client: Any = None,
    sample_rate: float | None = None,
    rng: random.Random | None = None,
    force: bool = False,
) -> dict[str, Any] | None:
    """Sample a live turn, run the judge, and emit Langfuse scores for trend dashboards."""
    if not trace_id:
        return None
    if not force and not should_sample_turn(sample_rate=sample_rate, rng=rng):
        return None

    scores = await judge_turn(
        prompt=prompt,
        answer=answer,
        tool_data=tool_data,
        rag_sources=rag_sources,
        llm_client=llm_client,
    )
    reason = scores.get("reason") or None
    for metric in ("faithfulness", "tool_grounding", "helpfulness", "overall"):
        await fin_tracer.record_score(
            trace_id,
            f"eval_{metric}",
            float(scores[metric]),
            comment=reason if metric == "overall" else None,
        )
    return scores
