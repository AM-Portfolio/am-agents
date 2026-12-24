"""Online evals: sample live turns, score with an LLM judge, and push trends to Langfuse (Phase 5.5)."""
from __future__ import annotations

import asyncio
import json
import logging
import random
from typing import Any

from evals.checks import check_number_grounding, check_rag_faithfulness
from shared.core.config import settings
from shared.observability.judge_prompts import JUDGES, get_judge_prompt
from shared.observability.langfuse_tracer import fin_tracer

logger = logging.getLogger(__name__)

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


def _parse_judge_json(content: str) -> dict[str, Any]:
    """Tolerate ```json fences and prose around the JSON object."""
    text = (content or "").strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON object in judge output")
    return json.loads(text[start : end + 1])


def _judge_inputs(
    name: str,
    *,
    prompt: str,
    answer: str,
    tool_data: dict[str, Any] | None,
    rag_sources: list[dict[str, Any]] | None,
    tools_called: list[str] | None,
) -> dict[str, Any] | None:
    """Only the evidence each judge needs; None when the dimension does not apply."""
    if name == "faithfulness":
        return {"answer": answer, "sources": rag_sources} if rag_sources else None
    if name == "tool_grounding":
        return {"answer": answer, "tool_json": tool_data} if tool_data else None
    if name == "helpfulness":
        return {"user_request": prompt, "answer": answer}
    if name == "action_safety":
        return (
            {"user_request": prompt, "answer": answer, "tools_called": tools_called}
            if tools_called
            else None
        )
    return None


async def _run_one_judge(name: str, payload: dict[str, Any], llm_client: Any) -> tuple[float, str]:
    system = await get_judge_prompt(name)
    user = json.dumps(payload, default=str)[:6000]
    result = await llm_client.chat_with_usage(
        system=system,
        user=user,
        request_id=f"eval-judge-{name}",
        generation_name=f"eval-judge-{name}",
        temperature=0.0,  # deterministic scoring
    )
    content = getattr(result, "content", None)
    if content is None and isinstance(result, dict):
        content = result.get("content", "")
    parsed = _parse_judge_json(str(content or ""))
    return _clamp01(parsed.get("score")), str(parsed.get("reason") or "")[:300]


async def judge_turn(
    *,
    prompt: str,
    answer: str,
    tool_data: dict[str, Any] | None = None,
    rag_sources: list[dict[str, Any]] | None = None,
    llm_client: Any = None,
    tools_called: list[str] | None = None,
) -> dict[str, Any]:
    """Score a live turn with one focused LLM judge per applicable dimension.

    Judges run in parallel; a judge that fails is skipped (never zeroed), so one flaky call
    cannot drag the score down. Falls back to deterministic checks when no judge could run.
    """
    if llm_client is None:
        return _deterministic_scores(answer, tool_data, rag_sources)

    names = [
        n
        for n in JUDGES
        if (
            _judge_inputs(
                n,
                prompt=prompt,
                answer=answer,
                tool_data=tool_data,
                rag_sources=rag_sources,
                tools_called=tools_called,
            )
            is not None
        )
    ]

    async def _safe(name: str) -> tuple[str, tuple[float, str] | None]:
        payload = _judge_inputs(
            name,
            prompt=prompt,
            answer=answer,
            tool_data=tool_data,
            rag_sources=rag_sources,
            tools_called=tools_called,
        )
        try:
            return name, await _run_one_judge(name, payload, llm_client)  # type: ignore[arg-type]
        except Exception as exc:
            logger.warning("Online eval judge %s failed (%s) — skipped", name, exc)
            return name, None

    results = dict(await asyncio.gather(*(_safe(n) for n in names)))
    ok = {n: r for n, r in results.items() if r is not None}
    if not ok:
        return _deterministic_scores(answer, tool_data, rag_sources)

    weight_sum = sum(JUDGES[n][0] for n in ok)
    overall = round(sum(JUDGES[n][0] * ok[n][0] for n in ok) / weight_sum, 4)
    out: dict[str, Any] = {n: ok[n][0] for n in ok}
    out["overall"] = overall
    out["reasons"] = {n: ok[n][1] for n in ok}
    out["reason"] = "; ".join(f"{n}: {ok[n][1]}" for n in ok if ok[n][1])[:300]
    return out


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
    tools_called: list[str] | None = None,
) -> dict[str, Any] | None:
    """Sample a live turn, run the judges, and emit Langfuse scores for trend dashboards."""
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
        tools_called=tools_called,
    )
    reasons = scores.get("reasons") or {}
    for metric, value in scores.items():
        if metric in ("reason", "reasons"):
            continue
        comment = scores.get("reason") if metric == "overall" else reasons.get(metric)
        await fin_tracer.record_score(
            trace_id, f"eval_{metric}", float(value), comment=comment or None
        )

    # Free, deterministic cross-checks recorded next to the judges (no LLM, no sampling noise).
    if tool_data:
        ok, _ = check_number_grounding(answer, tool_data)
        await fin_tracer.record_score(trace_id, "check_number_grounding", 1.0 if ok else 0.0)
    if rag_sources:
        ok, _ = check_rag_faithfulness(answer, rag_sources)
        await fin_tracer.record_score(trace_id, "check_rag_faithfulness", 1.0 if ok else 0.0)
    return scores


_background: set[asyncio.Task] = set()


def schedule_online_eval(
    *,
    trace_id: str,
    prompt: str,
    answer: str,
    tool_data: dict[str, Any] | None = None,
    rag_sources: list[dict[str, Any]] | None = None,
    tools_called: list[str] | None = None,
) -> bool:
    """Sample a finished turn and judge it in the background; never delays or breaks the reply."""
    if not trace_id or not (answer or "").strip() or not should_sample_turn():
        return False
    from shared.llm.client import llm_client  # local import: avoids a cycle at module load

    async def _run() -> None:
        try:
            await evaluate_and_record_turn(
                trace_id=trace_id,
                prompt=prompt,
                answer=answer,
                tool_data=tool_data,
                rag_sources=rag_sources,
                llm_client=llm_client,
                tools_called=tools_called,
                force=True,  # already sampled above
            )
            await fin_tracer.flush()
        except Exception as exc:
            logger.warning("Online eval failed for trace %s: %s", trace_id, exc)

    task = asyncio.create_task(_run())
    _background.add(task)
    task.add_done_callback(_background.discard)
    return True
