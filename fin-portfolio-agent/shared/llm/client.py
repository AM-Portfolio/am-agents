from __future__ import annotations

import logging
import json
import time
import os
import asyncio
import random
from dataclasses import dataclass
from typing import Any, AsyncIterator, Literal, Protocol, List, Dict, Optional, Tuple

import httpx
from pydantic import BaseModel, Field

from shared.core.config import settings
from shared.observability.agent_log import log_agent_error, log_agent_event, log_agent_warning
from shared.observability.log_events import AgentLogEvent
from shared.observability.logging_setup import get_logger

logger = get_logger("llm")


async def _record_fin_langfuse(
    *,
    generation_name: str,
    messages: list[dict[str, Any]],
    model: str,
    response: Any,
    tools: list[dict[str, Any]] | None = None,
    usage: dict[str, Any] | None = None,
    error: str | None = None,
    tier: str | None = None,
    request_id: str = "fin-request",
) -> None:
    """Send LLM generation to Langfuse (includes system prompt in input)."""
    if not settings.LANGFUSE_ENABLED:
        return
    try:
        from shared.context.request_context import trace_id_var
        from shared.observability.langfuse_tracer import fin_tracer

        trace_id = trace_id_var.get() or request_id
        await fin_tracer.record_generation(
            trace_id,
            name=generation_name,
            model=model,
            messages=messages,
            response=response,
            tools=tools,
            usage=usage,
            error=error,
            tier=tier,
        )
    except Exception as exc:
        logger.warning("Langfuse record_generation failed: %s", exc)


# ---------------------------------------------------------------------------
# Phase 0b â€” Fallback chain primitives
# ---------------------------------------------------------------------------

class FallbackLLMError(RuntimeError):
    """Raised when all 3 tiers of the fallback chain are exhausted."""

    def __init__(self, trace_id: str, tier_errors: list[str]) -> None:
        self.trace_id = trace_id
        self.tier_errors = tier_errors
        summary = " | ".join(f"[{i+1}] {e}" for i, e in enumerate(tier_errors))
        super().__init__(f"All LLM tiers failed (traceId={trace_id}): {summary}")


@dataclass
class TierSpec:
    """One entry in the 3-tier fallback chain."""
    label: str          # "A", "B", "C"
    base_url: str
    model: str
    api_key: str

    @property
    def available(self) -> bool:
        return bool(self.api_key.strip())


def _build_fallback_chain() -> list[TierSpec]:
    """Construct Plan A â†’ B â†’ C from config, skipping tiers without keys."""
    chain = [
        TierSpec(
            label="A",
            base_url=settings.LLM_PLAN_A_BASE_URL.rstrip("/"),
            model=settings.LLM_PLAN_A_MODEL,
            api_key=settings.LLM_PLAN_A_API_KEY,
        ),
        TierSpec(
            label="B",
            base_url=settings.LLM_PLAN_B_BASE_URL.rstrip("/"),
            model=settings.LLM_PLAN_B_MODEL,
            api_key=settings.LLM_PLAN_B_API_KEY,
        ),
        TierSpec(
            label="C",
            base_url=settings.LLM_PLAN_C_BASE_URL.rstrip("/"),
            model=settings.LLM_PLAN_C_MODEL,
            api_key=settings.LLM_PLAN_C_API_KEY,
        ),
    ]
    return [t for t in chain if t.available]


# Status codes that trigger a retry within the same tier before falling back
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
# Status codes that mean "bad request / auth" â€” skip retries, promote immediately
_PROMOTE_STATUS = {400, 401, 403, 404, 422}

_STRONGER_TASK_TYPES = frozenset({"write_proposal", "multi_tool"})


class TierCircuitBreaker:
    """Per-tier circuit breaker with closed -> open -> half-open states."""

    def __init__(self) -> None:
        self._failures: dict[str, int] = {}
        self._open_until: dict[str, float] = {}

    def state(self, label: str, now: float | None = None) -> str:
        t = time.monotonic() if now is None else now
        until = self._open_until.get(label, 0.0)
        if until <= 0.0:
            return "closed"
        if t < until:
            return "open"
        return "half_open"

    def is_open(self, label: str, now: float | None = None) -> bool:
        return self.state(label, now=now) == "open"

    def record_success(self, label: str) -> None:
        self._failures[label] = 0
        self._open_until.pop(label, None)

    def record_failure(self, label: str, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        threshold = max(1, settings.LLM_BREAKER_FAILURE_THRESHOLD)
        cooldown = max(0.0, settings.LLM_BREAKER_COOLDOWN_SECONDS)
        if self.state(label, now=t) == "half_open":
            self._failures[label] = threshold
            self._open_until[label] = t + cooldown
            return
        count = self._failures.get(label, 0) + 1
        self._failures[label] = count
        if count >= threshold:
            self._open_until[label] = t + cooldown

    def reset(self) -> None:
        self._failures.clear()
        self._open_until.clear()


class FailoverMetrics:
    """Tracks per-tier LLM completions and Tier-A failover ratio."""

    def __init__(self) -> None:
        self.total_calls: int = 0
        self.tier_success_counts: dict[str, int] = {}
        self.failover_counts: dict[str, int] = {}
        self.tier_a_failovers: int = 0

    def record(self, *, primary_label: str, winning_label: str) -> bool:
        self.total_calls += 1
        self.tier_success_counts[winning_label] = (
            self.tier_success_counts.get(winning_label, 0) + 1
        )
        failed_over = winning_label != primary_label
        if failed_over:
            key = f"{primary_label}->{winning_label}"
            self.failover_counts[key] = self.failover_counts.get(key, 0) + 1
            if primary_label == "A":
                self.tier_a_failovers += 1
        return failed_over

    @property
    def tier_a_failover_ratio(self) -> float:
        if self.total_calls == 0:
            return 0.0
        return self.tier_a_failovers / self.total_calls

    def reset(self) -> None:
        self.total_calls = 0
        self.tier_success_counts.clear()
        self.failover_counts.clear()
        self.tier_a_failovers = 0


tier_breaker = TierCircuitBreaker()
failover_metrics = FailoverMetrics()


def reset_llm_fallback_state() -> None:
    """Reset in-process breaker and failover counters (used in tests)."""
    tier_breaker.reset()
    failover_metrics.reset()


def select_fallback_chain(task_type: str | None = None) -> list[TierSpec]:
    """Order tiers by task complexity; stronger tier leads for writes/multi-tool."""
    chain = list(_build_fallback_chain())
    if task_type in _STRONGER_TASK_TYPES and len(chain) > 1:
        order = {"B": 0, "C": 1, "A": 2}
        chain.sort(key=lambda t: order.get(t.label, 99))
    return chain


async def _attempt_completion(
    *,
    tier: TierSpec,
    payload: dict[str, Any],
    timeout: float,
) -> dict[str, Any]:
    """Single HTTP attempt against one tier. Returns parsed JSON or raises."""
    url = f"{tier.base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {tier.api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, headers=headers, json=payload)
    if resp.status_code != 200:
        raise httpx.HTTPStatusError(
            f"HTTP {resp.status_code}: {resp.text[:300]}",
            request=resp.request,
            response=resp,
        )
    return resp.json()


async def _attempt_stream_completion(
    *,
    tier: TierSpec,
    payload: dict[str, Any],
    timeout: float,
    on_token: Any | None = None,
) -> dict[str, Any]:
    """Single streaming HTTP attempt against one tier; returns OpenAI-like dict."""
    url = f"{tier.base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {tier.api_key}",
        "Content-Type": "application/json",
    }
    stream_payload = {
        **payload,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    parts: list[str] = []
    usage_raw: dict[str, int] = {}
    model = tier.model
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("POST", url, headers=headers, json=stream_payload) as resp:
            if resp.status_code != 200:
                body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise httpx.HTTPStatusError(
                    f"HTTP {resp.status_code}: {body[:300]}",
                    request=resp.request,
                    response=resp,
                )
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data: "):
                    continue
                raw = line[6:].strip()
                if raw == "[DONE]":
                    break
                try:
                    chunk = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if chunk.get("model"):
                    model = str(chunk["model"])
                if chunk.get("usage"):
                    u = chunk["usage"]
                    usage_raw = {
                        "prompt_tokens": int(u.get("prompt_tokens") or 0),
                        "completion_tokens": int(u.get("completion_tokens") or 0),
                        "total_tokens": int(u.get("total_tokens") or 0),
                    }
                delta = (chunk.get("choices") or [{}])[0].get("delta") or {}
                token = delta.get("content")
                if token:
                    parts.append(token)
                    if on_token:
                        await on_token(token)
    return {
        "choices": [{"message": {"role": "assistant", "content": "".join(parts)}}],
        "model": model,
        "usage": usage_raw,
    }


async def _record_failover_span(
    *,
    trace_id: str,
    primary_label: str,
    winning_label: str,
    model: str,
    tier_errors: list[str],
) -> None:
    """Emit failover telemetry to Langfuse and log alert if Tier-A failover ratio breaches threshold."""
    ratio = failover_metrics.tier_a_failover_ratio
    if (
        primary_label == "A"
        and failover_metrics.total_calls >= 4
        and ratio > settings.LLM_TIER_A_FAILOVER_ALERT_RATIO
    ):
        logger.warning(
            "ALERT: LLM Tier-A failover ratio %.2f exceeds threshold %.2f (failovers=%d/%d)",
            ratio,
            settings.LLM_TIER_A_FAILOVER_ALERT_RATIO,
            failover_metrics.tier_a_failovers,
            failover_metrics.total_calls,
        )
    if not settings.LANGFUSE_ENABLED:
        return
    try:
        from shared.observability.langfuse_tracer import fin_tracer

        await fin_tracer.record_span(
            trace_id,
            "llm.failover",
            input_data={"primary_tier": primary_label, "errors": tier_errors},
            output_data={"winning_tier": winning_label, "model": model},
            metadata={
                "primary_tier": primary_label,
                "winning_tier": winning_label,
                "tier_a_failover_ratio": round(ratio, 4),
            },
            level="WARNING",
        )
    except Exception as exc:
        logger.warning("Langfuse failover span failed: %s", exc)


async def _call_with_fallback(
    *,
    messages: list[dict[str, str]],
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    request_id: str = "fin-request",
    generation_name: str = "fin-agent",
    backend: str | None = None,
    stream: bool = False,
    on_token: Any | None = None,
    task_type: str | None = None,
) -> Tuple[dict[str, Any], TierSpec]:
    """
    Runs the 3-tier fallback chain:
      Plan A -> Plan B -> Plan C (or B -> C -> A for write_proposal / multi_tool)

    Within each tier:
      - Skips tier if its circuit breaker is open
      - Attempts up to LLM_MAX_RETRIES_PER_TIER times on 429 / 5xx
      - Uses exponential backoff (LLM_RETRY_BACKOFF_SECONDS * 2^attempt)
      - Hard per-attempt timeout of LLM_ATTEMPT_TIMEOUT_SECONDS

    Raises FallbackLLMError with a traceId when all tiers are exhausted.
    Raises TokenBudgetExceededError when AI_MAX_TOKENS_PER_TURN is reached.
    """
    from shared.agents.token_budget import assert_within_budget, record_turn_tokens

    import uuid
    trace_id = request_id or str(uuid.uuid4())

    assert_within_budget()

    chain = select_fallback_chain(task_type=task_type)
    if not chain:
        raise FallbackLLMError(
            trace_id=trace_id,
            tier_errors=["No LLM tiers configured — set LLM_PLAN_A_API_KEY or LITELLM_MASTER_KEY"],
        )

    primary_label = chain[0].label
    tier_errors: list[str] = []
    attempt_timeout = settings.LLM_ATTEMPT_TIMEOUT_SECONDS
    max_retries = settings.LLM_MAX_RETRIES_PER_TIER
    base_backoff = settings.LLM_RETRY_BACKOFF_SECONDS

    for tier in chain:
        if tier_breaker.is_open(tier.label):
            err = f"Plan {tier.label}: circuit open"
            logger.warning("Skipping %s (circuit breaker open)", tier.label)
            tier_errors.append(err)
            continue

        tier_failed = False
        for attempt in range(max_retries):
            payload: dict[str, Any] = {
                "model": tier.model,
                "messages": messages,
                "temperature": temperature if temperature is not None else settings.LLM_TEMPERATURE,
                "max_tokens": max_tokens if max_tokens is not None else settings.LLM_MAX_TOKENS,
                "stream": stream,
                "metadata": {
                    "request_id": trace_id,
                    "generation_name": generation_name,
                    "backend": backend,
                    "source": "fin-agent",
                    "tier": tier.label,
                },
            }
            if tools:
                payload["tools"] = tools
            if tool_choice:
                payload["tool_choice"] = tool_choice

            try:
                logger.debug(
                    "LLM attempt tier=%s model=%s stream=%s attempt=%d/%d",
                    tier.label, tier.model, stream, attempt + 1, max_retries,
                )
                if stream:
                    coro = _attempt_stream_completion(
                        tier=tier,
                        payload=payload,
                        timeout=attempt_timeout,
                        on_token=on_token,
                    )
                else:
                    coro = _attempt_completion(
                        tier=tier,
                        payload=payload,
                        timeout=attempt_timeout,
                    )
                data = await asyncio.wait_for(
                    coro,
                    timeout=attempt_timeout + 1.0,  # outer safety net
                )
                tier_breaker.record_success(tier.label)
                failed_over = failover_metrics.record(
                    primary_label=primary_label,
                    winning_label=tier.label,
                )
                if failed_over:
                    await _record_failover_span(
                        trace_id=trace_id,
                        primary_label=primary_label,
                        winning_label=tier.label,
                        model=tier.model,
                        tier_errors=tier_errors,
                    )
                log_agent_event(
                    logger,
                    AgentLogEvent.LLM_SUCCESS,
                    tier=tier.label,
                    model=tier.model,
                    attempt=attempt + 1,
                )
                message = data.get("choices", [{}])[0].get("message", {})
                await _record_fin_langfuse(
                    generation_name=generation_name,
                    messages=messages,
                    model=tier.model,
                    response=message,
                    tools=tools,
                    usage=data.get("usage"),
                    tier=tier.label,
                    request_id=trace_id,
                )
                record_turn_tokens(data.get("usage"))
                return data, tier

            except asyncio.TimeoutError:
                err = f"Plan {tier.label}: timeout after {attempt_timeout}s"
                log_agent_warning(
                    logger,
                    AgentLogEvent.LLM_FAILURE,
                    tier=tier.label,
                    reason="timeout",
                    attempt=attempt + 1,
                )
                tier_errors.append(err)
                tier_failed = True
                break  # promote immediately on timeout — no retry

            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                err = f"Plan {tier.label}: HTTP {status} {exc.response.text[:150]}"
                log_agent_warning(
                    logger,
                    AgentLogEvent.LLM_FAILURE,
                    tier=tier.label,
                    http_status=status,
                    detail=exc.response.text[:150],
                    attempt=attempt + 1,
                )

                if status in _PROMOTE_STATUS:
                    tier_errors.append(err)
                    tier_failed = True
                    break  # no point retrying 401/403 etc.

                if status in _RETRYABLE_STATUS and attempt < max_retries - 1:
                    backoff = base_backoff * (2 ** attempt) + random.uniform(0, 0.5)
                    logger.info("429/5xx — backing off %.1fs before retry", backoff)
                    await asyncio.sleep(backoff)
                    continue

                tier_errors.append(err)
                tier_failed = True
                break

            except Exception as exc:  # noqa: BLE001
                err = f"Plan {tier.label}: {type(exc).__name__}: {exc}"
                log_agent_warning(
                    logger,
                    AgentLogEvent.LLM_FAILURE,
                    tier=tier.label,
                    reason=type(exc).__name__,
                    detail=str(exc)[:200],
                    attempt=attempt + 1,
                )
                tier_errors.append(err)
                tier_failed = True
                break

        if tier_failed:
            tier_breaker.record_failure(tier.label)

    log_agent_error(
        logger,
        AgentLogEvent.LLM_ALL_TIERS_FAILED,
        error="; ".join(tier_errors),
        trace_id=trace_id,
    )
    await _record_fin_langfuse(
        generation_name=generation_name,
        messages=messages,
        model="none",
        response="",
        tools=tools,
        error="; ".join(tier_errors),
        request_id=trace_id,
    )
    raise FallbackLLMError(trace_id=trace_id, tier_errors=tier_errors)


class LlmCallResult(BaseModel):
    content: str
    model: str
    usage: dict[str, int] = Field(default_factory=dict)
    cost_usd: float | None = None
    latency_ms: int = 0
    gateway_trace_id: str | None = None


async def _emit_langfuse(
    prompt_key: str,
    messages: List[Dict[str, str]],
    output: str,
    model: str,
    error: str | None = None,
    usage: dict | None = None,
) -> None:
    if not settings.LANGFUSE_ENABLED:
        return
    pk = settings.LANGFUSE_PUBLIC_KEY
    sk = settings.LANGFUSE_SECRET_KEY
    host = settings.LANGFUSE_HOST.rstrip("/")
    if not pk or not sk or not host:
        logger.warning("LANGFUSE_ENABLED but public/secret keys or host are missing")
        return
    
    import base64
    import uuid
    from datetime import datetime, timezone
    
    auth = base64.b64encode(f"{pk}:{sk}".encode()).decode()
    try:
        from shared.context.request_context import trace_id_var, session_id_var, user_id_var
        req_trace = trace_id_var.get()
        req_sess = session_id_var.get()
        req_user = user_id_var.get()
    except Exception:
        req_trace = ""
        req_sess = ""
        req_user = "fin-agent"
    
    trace_id = req_trace if req_trace else str(uuid.uuid4())
    session_id = req_sess if req_sess else trace_id
    user_id = req_user if req_user else "fin-agent"
    gen_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()
    max_chars = settings.LANGFUSE_TRACE_MAX_OUTPUT_CHARS
    
    # Format system/user inputs for Langfuse
    system = ""
    user = []
    for msg in messages:
        role = msg.get("role")
        content = msg.get("content") or ""
        if role == "system":
            system = content
        else:
            user.append(f"{role.capitalize()}: {content}")
    user_str = "\n".join(user)
    
    meta = {
        "source": "fin-agent",
        "prompt_key": prompt_key,
    }
    
    batch = [
        {
            "id": str(uuid.uuid4()),
            "type": "trace-create",
            "timestamp": now,
            "body": {
                "id": trace_id,
                "name": f"llm.{prompt_key}",
                "userId": user_id,
                "sessionId": session_id,
                "tags": ["fin-agent", "llm", prompt_key],
                "metadata": meta,
                "input": {"system": system[:max_chars], "user": user_str[:max_chars]},
                "output": (error or output)[:max_chars],
            },
        },
        {
            "id": str(uuid.uuid4()),
            "type": "generation-create",
            "timestamp": now,
            "body": {
                "id": gen_id,
                "traceId": trace_id,
                "name": prompt_key,
                "model": model,
                "input": [{"role": m.get("role"), "content": m.get("content", "")[:max_chars]} for m in messages],
                "output": (error or output)[:max_chars],
                "metadata": meta,
                "level": "ERROR" if error else "DEFAULT",
                "statusMessage": error,
                **({"usage": {
                    "promptTokens": usage.get("prompt_tokens"),
                    "completionTokens": usage.get("completion_tokens"),
                    "totalTokens": usage.get("total_tokens")
                }} if usage else {})
            },
        },
    ]
    
    try:
        async with httpx.AsyncClient() as c:
            resp = await c.post(
                f"{host}/api/public/ingestion",
                headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
                json={"batch": batch}
            )
            if resp.status_code not in {200, 207}:
                logger.warning(f"Langfuse ingestion returned status {resp.status_code}")
    except Exception as e:
        logger.warning(f"Langfuse ingestion failed: {e}")

async def emit_langfuse_span(name: str, input_args: dict, result: Any, start_time: float) -> None:
    if not settings.LANGFUSE_ENABLED:
        return
    pk = settings.LANGFUSE_PUBLIC_KEY
    sk = settings.LANGFUSE_SECRET_KEY
    host = settings.LANGFUSE_HOST.rstrip("/")
    if not pk or not sk or not host:
        return
    import base64, uuid, json
    from datetime import datetime, timezone
    
    auth = base64.b64encode(f"{pk}:{sk}".encode()).decode()
    try:
        from shared.context.request_context import trace_id_var
        req_trace = trace_id_var.get()
    except Exception:
        req_trace = ""
    
    trace_id = req_trace if req_trace else str(uuid.uuid4())
    span_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    
    input_str = json.dumps(input_args, default=str)
    output_str = json.dumps(result, default=str) if not isinstance(result, str) else result
    max_chars = settings.LANGFUSE_TRACE_MAX_OUTPUT_CHARS
    
    batch = [{
        "id": str(uuid.uuid4()),
        "type": "span-create",
        "timestamp": now.isoformat(),
        "body": {
            "id": span_id,
            "traceId": trace_id,
            "name": name,
            "startTime": datetime.fromtimestamp(start_time, timezone.utc).isoformat(),
            "endTime": now.isoformat(),
            "input": input_str[:max_chars],
            "output": output_str[:max_chars],
        }
    }]
    try:
        async with httpx.AsyncClient() as c:
            await c.post(f"{host}/api/public/ingestion", headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"}, json={"batch": batch})
    except Exception as e:
        logger.warning(f"Langfuse span ingestion failed: {e}")


class DirectLiteLLMClient:
    routing: Literal["gateway", "direct"] = "direct"

    def __init__(self) -> None:
        base_url = settings.LITELLM_BASE_URL.strip() if settings.LITELLM_BASE_URL else ""
        openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        together_key = (settings.LITELLM_MASTER_KEY or settings.TOGETHER_API_KEY or "").strip()
        
        if not base_url:
            # Fall back to OpenRouter if key is present and together key is default/empty/expired
            if openrouter_key and (not together_key or together_key == "CHANGE_ME" or "bff39f3" in together_key):
                base_url = "https://openrouter.ai/api/v1"
                self.api_key = openrouter_key
            else:
                base_url = "https://api.together.ai/v1"
                self.api_key = together_key
        else:
            self.api_key = together_key
            
        self.base_url = base_url.rstrip("/")
        self.timeout = settings.LLM_TIMEOUT_SECONDS
        
        # Resolve Model
        self.model = settings.LLM_PLANNER_MODEL
        if "openrouter.ai" in self.base_url:
            self.model = "meta-models/muse-glimmer-30b"

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise ValueError("LITELLM_MASTER_KEY or TOGETHER_API_KEY is required for direct LLM calls")
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _metadata(self, *, request_id: str, generation_name: str, backend: str | None) -> dict[str, Any]:
        return {
            "request_id": request_id,
            "generation_name": generation_name,
            "backend": backend,
            "source": "fin-agent",
        }

    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[str] = None,
        request_id: str = "fin-request",
    ) -> Any:
        try:
            data, tier = await _call_with_fallback(
                messages=messages,
                tools=tools,
                tool_choice=tool_choice,
                temperature=temperature,
                request_id=request_id,
                generation_name="fin.chat",
                backend="finance",
            )
        except FallbackLLMError as exc:
            # Return structured ERROR so callers never get a blank crash
            return {
                "error": True,
                "traceId": exc.trace_id,
                "message": "LLM unavailable â€” all providers failed",
                "details": exc.tier_errors,
            }
        except Exception as exc:
            from shared.agents.token_budget import TokenBudgetExceededError

            if isinstance(exc, TokenBudgetExceededError):
                return {
                    "error": True,
                    "code": "TOKEN_BUDGET_EXCEEDED",
                    "message": str(exc),
                    "tokensUsed": exc.used,
                    "tokenLimit": exc.limit,
                }
            raise

        message = data["choices"][0]["message"]
        content = message.get("content") or ""
        if message.get("tool_calls"):
            return message
        return content



    async def chat_with_usage(
        self,
        *,
        system: str,
        user: str,
        request_id: str,
        backend: str | None = None,
        generation_name: str = "fin-agent",
        temperature: float | None = None,
    ) -> LlmCallResult:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        started = time.perf_counter()
        data, tier = await _call_with_fallback(
            messages=messages,
            temperature=temperature,
            request_id=request_id,
            generation_name=generation_name,
            backend=backend,
        )
        content = data["choices"][0]["message"].get("content") or ""
        usage_raw = data.get("usage") or {}
        return LlmCallResult(
            content=content,
            model=str(data.get("model") or tier.model),
            usage={
                "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
                "completion_tokens": int(usage_raw.get("completion_tokens") or 0),
                "total_tokens": int(usage_raw.get("total_tokens") or 0),
            },
            latency_ms=int((time.perf_counter() - started) * 1000),
        )


    async def chat_stream_with_usage(
        self,
        *,
        system: str,
        user: str,
        request_id: str,
        backend: str | None = None,
        generation_name: str = "fin-agent",
        temperature: float | None = None,
        on_token: Any | None = None,
        task_type: str | None = None,
    ) -> LlmCallResult:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        started = time.perf_counter()
        data, tier = await _call_with_fallback(
            messages=messages,
            temperature=temperature,
            request_id=request_id,
            generation_name=generation_name,
            backend=backend,
            stream=True,
            on_token=on_token,
            task_type=task_type,
        )
        content = data["choices"][0]["message"].get("content") or ""
        usage_raw = data.get("usage") or {}
        return LlmCallResult(
            content=content,
            model=str(data.get("model") or tier.model),
            usage={
                "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
                "completion_tokens": int(usage_raw.get("completion_tokens") or 0),
                "total_tokens": int(usage_raw.get("total_tokens") or 0),
            },
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    async def health_check(self) -> bool:
        if not self.api_key:
            return False
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{self.base_url}/health",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                return resp.status_code == 200
        except Exception:
            return False


class GatewayLLMClient:
    routing: Literal["gateway", "direct"] = "gateway"

    def __init__(self) -> None:
        self.base_url = settings.MCP_GATEWAY_BASE_URL.rstrip("/")
        self.timeout = settings.LLM_TIMEOUT_SECONDS
        self._token: str | None = None
        self._token_expires_at: float = 0.0

    @property
    def available(self) -> bool:
        if settings.MCP_GATEWAY_AUTH_DISABLED:
            return True
        return bool(settings.AM_MCP_CLIENT_SECRET)

    async def _get_access_token(self) -> str | None:
        if settings.MCP_GATEWAY_AUTH_DISABLED:
            return None
        if self._token and time.time() < self._token_expires_at - 30:
            return self._token
        if not settings.AM_MCP_CLIENT_SECRET or not settings.KEYCLOAK_TOKEN_URL:
            raise ValueError("Gateway auth requires AM_MCP_CLIENT_SECRET and KEYCLOAK_TOKEN_URL")
        data = {
            "grant_type": "client_credentials",
            "client_id": settings.AM_MCP_CLIENT_ID,
            "client_secret": settings.AM_MCP_CLIENT_SECRET,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(settings.KEYCLOAK_TOKEN_URL, data=data)
            resp.raise_for_status()
            body = resp.json()
        self._token = body["access_token"]
        self._token_expires_at = time.time() + int(body.get("expires_in", 300))
        return self._token

    def _headers(self, token: str | None) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        elif not settings.MCP_GATEWAY_AUTH_DISABLED:
            raise ValueError("No gateway access token available")
        return headers

    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[str] = None,
        request_id: str = "fin-request",
    ) -> Any:
        url = f"{self.base_url}/api/v1/agent/llm/completions"
        payload = {
            "messages": messages,
            "model": settings.LLM_PLANNER_MODEL,
            "temperature": temperature,
            "max_tokens": settings.LLM_MAX_TOKENS,
            "sessionId": request_id,
            "testId": request_id,
            "source": "fin-agent",
        }
        if tools:
            payload["tools"] = tools
        if tool_choice:
            payload["tool_choice"] = tool_choice

        from shared.agents.token_budget import assert_within_budget, record_turn_tokens

        assert_within_budget()
        try:
            token = await self._get_access_token()
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(url, headers=self._headers(token), json=payload)
                if resp.status_code != 200:
                    err_text = resp.text[:500]
                    raise RuntimeError(f"Gateway LLM failed [{resp.status_code}]: {err_text}")
                data = resp.json()
        except Exception as exc:
            logger.warning("GatewayLLMClient.chat failed (%s) — falling back to 3-tier chain", exc)
            fb_data, _tier = await _call_with_fallback(
                messages=messages,
                tools=tools,
                tool_choice=tool_choice,
                temperature=temperature,
                request_id=request_id,
                generation_name="fin.chat",
                backend="gateway-fallback",
            )
            message = fb_data["choices"][0]["message"]
            if message.get("tool_calls"):
                return message
            return message.get("content") or ""

        record_turn_tokens(data.get("usage"))

        content = data.get("content") or ""
        output_str = json.dumps(data.get("tool_calls")) if data.get("tool_calls") else content
        usage = data.get("usage")
        await _record_fin_langfuse(
            generation_name="fin.chat",
            messages=messages,
            model=settings.LLM_PLANNER_MODEL,
            response=data,
            tools=tools,
            usage=usage,
            request_id=request_id,
        )

        if data.get("tool_calls"):
            return data
        return content

    async def chat_with_usage(
        self,
        *,
        system: str,
        user: str,
        request_id: str,
        backend: str | None = None,
        generation_name: str = "fin-agent",
        temperature: float | None = None,
    ) -> LlmCallResult:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        started = time.perf_counter()
        url = f"{self.base_url}/api/v1/agent/llm/completions"
        payload = {
            "messages": messages,
            "model": settings.LLM_PLANNER_MODEL,
            "temperature": temperature if temperature is not None else settings.LLM_TEMPERATURE,
            "max_tokens": settings.LLM_MAX_TOKENS,
            "sessionId": request_id,
            "testId": request_id,
            "source": "fin-agent",
        }
        try:
            token = await self._get_access_token()
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(url, headers=self._headers(token), json=payload)
                if resp.status_code != 200:
                    err_text = resp.text[:500]
                    raise RuntimeError(f"Gateway LLM failed [{resp.status_code}]: {err_text}")
                data = resp.json()
        except Exception as exc:
            logger.warning(
                "GatewayLLMClient.chat_with_usage failed (%s) — falling back to 3-tier chain",
                exc,
            )
            fb_data, tier = await _call_with_fallback(
                messages=messages,
                temperature=temperature,
                request_id=request_id,
                generation_name=generation_name,
                backend=backend or "gateway-fallback",
            )
            fb_content = fb_data["choices"][0]["message"].get("content") or ""
            fb_usage = fb_data.get("usage") or {}
            return LlmCallResult(
                content=fb_content,
                model=str(fb_data.get("model") or tier.model),
                usage={
                    "prompt_tokens": int(fb_usage.get("prompt_tokens") or 0),
                    "completion_tokens": int(fb_usage.get("completion_tokens") or 0),
                    "total_tokens": int(fb_usage.get("total_tokens") or 0),
                },
                latency_ms=int((time.perf_counter() - started) * 1000),
            )

        content = data["content"]
        usage = data.get("usage") or {}
        asyncio.create_task(_emit_langfuse(generation_name, messages, content, settings.LLM_PLANNER_MODEL, usage=usage))

        return LlmCallResult(
            content=content,
            model=settings.LLM_PLANNER_MODEL,
            usage={
                "prompt_tokens": int(usage.get("prompt_tokens") or 0),
                "completion_tokens": int(usage.get("completion_tokens") or 0),
                "total_tokens": int(usage.get("total_tokens") or 0),
            },
            latency_ms=int((time.perf_counter() - started) * 1000),
        )

    async def chat_stream_with_usage(
        self,
        *,
        system: str,
        user: str,
        request_id: str,
        backend: str | None = None,
        generation_name: str = "fin-agent",
        temperature: float | None = None,
        on_token: Any | None = None,
    ) -> LlmCallResult:
        return await self.chat_with_usage(
            system=system,
            user=user,
            request_id=request_id,
            backend=backend,
            generation_name=generation_name,
            temperature=temperature,
        )

    async def health_check(self) -> bool:
        try:
            token = await self._get_access_token()
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{self.base_url}/health",
                    headers=self._headers(token),
                )
                return resp.status_code == 200
        except Exception:
            return False


class LLMClientWrapper:
    """Wrapper that resolves direct vs gateway routing and exposes a single singleton interface."""
    
    def __init__(self) -> None:
        self._client = None
        
    @property
    def client(self):
        if self._client is None:
            routing = settings.LLM_ROUTING.lower()
            if routing == "gateway":
                self._client = GatewayLLMClient()
            else:
                self._client = DirectLiteLLMClient()
        return self._client
        
    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[str] = None,
        request_id: str = "fin-request",
    ) -> Any:
        return await self.client.chat(
            messages=messages,
            temperature=temperature,
            tools=tools,
            tool_choice=tool_choice,
            request_id=request_id,
        )

    async def chat_with_usage(self, **kwargs) -> LlmCallResult:
        return await self.client.chat_with_usage(**kwargs)

    async def chat_stream_with_usage(self, **kwargs) -> LlmCallResult:
        return await self.client.chat_stream_with_usage(**kwargs)

    async def health_check(self) -> bool:
        return await self.client.health_check()


llm_client = LLMClientWrapper()
