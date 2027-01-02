"""
FinanceAgent — LangGraph ReAct agent.
Replaces the monolithic ChatAgent in chatbot/bot.py with:
  - Tool registry integration (all tools loaded dynamically)
  - Parallel tool execution via asyncio.gather
  - Circuit breaker (timeout per tool)
  - ContextVar aware (userId/traceId available in all tools)
  - Intent formatting via deterministic IntentFormatter
"""
import json
import logging
import asyncio
import contextvars
from typing import TypedDict, Annotated, List, Dict, Any, Optional
import operator

from langchain_core.messages import (
    HumanMessage, SystemMessage, BaseMessage, ToolMessage, AIMessage
)
from langgraph.graph import StateGraph, END

from shared.llm.client import llm_client
from shared.observability.online_eval import schedule_online_eval
from shared.tools.registry import TOOL_REGISTRY, execute_tool
from shared.formatters.intent_formatter import resolve_intent, parse_agent_result
from shared.formatters.user_response import sanitize_user_response
from shared.prompts.managed import (
    WRITES_DISABLED_NOTICE,
    current_system_prompt,
    refresh_system_prompt,
    routed_system_prompt,
)
from shared.prompts.domains import tools_for_domain
from shared.agents.domain_router import route_domain, turn_domain_var, turn_prompt_var
from shared.schemas.intent import AiIntentResponse, WidgetId
from shared.streaming.heartbeat import HEARTBEAT, SSE_KEEPALIVE, with_heartbeat
from shared.actions.propose import deferred_write_result, is_write_tool, propose_write
from shared.context.request_context import user_id_var, trace_id_var, session_id_var
from shared.core.config import settings
from shared.streaming.events import (
    token_event, tool_start_event, tool_end_event,
    widget_event, done_event, error_event, cancelled_event, status_event
)
from shared.agents.write_intent import ensure_write_tools, drop_live_order_tools
from shared.agents.llm_tool_coercion import coerce_llm_tool_response, describe_coercion
from shared.agents.data_question_router import (
    build_forced_tool_call,
    match_data_question,
    match_static_reply,
)
from shared.agents.token_budget import (
    current_turn_tokens,
    reset_turn_token_budget,
    token_budget_exceeded,
)
from shared.mcp_ext.tools import _BIND_USERID_TOOLS
from shared.formatters.tool_fallback import build_tool_fallback_answer, needs_tool_fallback
from shared.formatters.tool_payload import unwrap_tool_payload
from shared.tools.compressor import compress
from shared.observability.agent_log import log_agent_error, log_agent_event, log_agent_warning
from shared.observability.langfuse_tracer import fin_tracer
from shared.observability.log_events import AgentLogEvent
from shared.observability.logging_setup import get_logger


logger = get_logger("finance_agent")

TOOL_DATA_CACHE = {} # trace_id -> dict

# ─── Dynamic Module Loading ──────────────────────────────────────────────────

if settings.ENABLE_PORTFOLIO_ANALYSIS:
    try:
        import am_fin_portfolio_analysis.tools.portfolio_tools  # noqa
        import am_fin_portfolio_analysis.tools.analysis_tools   # noqa
        import am_fin_portfolio_analysis.tools.trade_tools      # noqa
        logger.info("Portfolio Analysis module loaded.")
        log_agent_event(logger, AgentLogEvent.MODULE_LOAD, module="portfolio_analysis")
        try:
            from shared.mcp_ext.tools import register_mcp_tools
            mcp_count = register_mcp_tools(override=True)
            log_agent_event(
                logger,
                AgentLogEvent.MODULE_LOAD,
                module="mcp_tools",
                tool_count=mcp_count,
            )
        except Exception as mcp_err:
            log_agent_error(
                logger,
                AgentLogEvent.MODULE_LOAD_ERROR,
                error=mcp_err,
                module="mcp_tools",
                exc_info=True,
            )
    except ImportError as e:
        log_agent_error(
            logger,
            AgentLogEvent.MODULE_LOAD_ERROR,
            error=e,
            module="portfolio_analysis",
            exc_info=True,
        )

if settings.ENABLE_API_TESTING:
    try:
        import am_fin_api_testing.tools.meta_tools       # noqa
        logger.info("✅ API Testing module loaded.")
    except ImportError as e:
        logger.error(f"❌ Failed to load API Testing module: {e}")

TOOL_TIMEOUT_SECONDS = settings.TOOL_TIMEOUT_SECONDS


# ─── LangGraph State ─────────────────────────────────────────────────────────

class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], operator.add]
    tools_called: List[str]          # accumulates tool names executed this turn
    final_response: Optional[str]
    tool_data: Annotated[Dict[str, Any], operator.or_]


# ─── System Prompt ────────────────────────────────────────────────────────────

# Assembled per turn from the Langfuse-managed parts (see shared/prompts/managed.py).
# SYSTEM_PROMPT is the built-in snapshot at import time, kept for tests/back-compat.
SYSTEM_PROMPT = current_system_prompt()


# ─── Turn limits (token / cost guardrails) ─────────────────────────────────────

def _tool_calls_exceeded(tools_called: list[str]) -> bool:
    limit = settings.AI_MAX_TOOL_CALLS_PER_TURN
    return limit > 0 and len(tools_called) >= limit


def _turn_cap_reached(state: AgentState) -> bool:
    return _tool_calls_exceeded(state.get("tools_called", [])) or token_budget_exceeded()


def _build_cap_response(state: AgentState) -> Dict[str, Any]:
    """Stop the graph after too many tool rounds or token budget — use fallback if MCP data exists."""
    tools_called = list(state.get("tools_called", []))
    tool_data = dict(state.get("tool_data") or {})
    fallback = build_tool_fallback_answer(tools_called, tool_data)
    if fallback:
        answer = sanitize_user_response(fallback)
    elif token_budget_exceeded():
        answer = sanitize_user_response(
            "This request used too many tokens. Please start a new chat or ask a simpler question."
        )
    else:
        answer = sanitize_user_response(
            "I couldn't complete that request after several attempts. "
            "Please try again with a simpler question."
        )
    log_agent_event(
        logger,
        AgentLogEvent.CHAT_COMPLETE,
        tools_called=tools_called,
        answer_preview=answer[:200],
        turn_cap=True,
        tokens_used=current_turn_tokens(),
        token_limit=settings.AI_MAX_TOKENS_PER_TURN,
    )
    return {
        "messages": [AIMessage(content=answer)],
        "final_response": answer,
        "tools_called": tools_called,
    }


# ─── Domain routing (step 1 of a routed turn) ──────────────────────────────────

async def _route_turn(message: str, history: List[Dict[str, str]], trace_id: str) -> Optional[str]:
    """Pick ONE fixed domain and set the per-turn prompt. None = legacy all-domains prompt."""
    turn_domain_var.set(None)
    turn_prompt_var.set(None)
    if not settings.AI_DOMAIN_ROUTING_ENABLED:
        return None
    route = await route_domain(
        message, history, chat=llm_client.chat, use_llm=settings.AI_DOMAIN_ROUTER_LLM,
        request_id=f"{trace_id}-router",
    )
    await fin_tracer.record_span(
        trace_id, "agent.domain_route", input_data=message[:500],
        output_data={"domain": route.domain, "source": route.source, "candidates": list(route.candidates)},
        metadata={"latency_s": route.latency_s},
    )
    log_agent_event(logger, AgentLogEvent.CHAT_START, routed_domain=route.domain, route_source=route.source,
                    route_latency_s=route.latency_s)
    if not route.domain:
        return None
    turn_domain_var.set(route.domain)
    turn_prompt_var.set(await routed_system_prompt(route.domain))
    return route.domain


# ─── Agent Node ───────────────────────────────────────────────────────────────

async def agent_node(state: AgentState) -> Dict[str, Any]:
    """LLM decides what tools to call next based on current state."""
    if _turn_cap_reached(state):
        return _build_cap_response(state)

    messages = state["messages"]

    # ── Dynamic tool retrieval via vector search ──────────────────────────────
    # Extract the last few messages to use as retrieval context.
    # This ensures that "execute now" or "go ahead" still find the relevant tools.
    search_context = []
    msgs_for_context = messages[-3:]  # Last 3 messages for context
    for m in msgs_for_context:
        if isinstance(m, (HumanMessage, AIMessage)):
            search_context.append(str(m.content))
    
    retrieval_query = "\n".join(search_context)

    try:
        from shared.tools.tool_index import retrieve_tools
        relevant_tools = retrieve_tools(retrieval_query, top_k=10) if retrieval_query else TOOL_REGISTRY
    except Exception:
        # Fallback to full registry if retrieval fails
        relevant_tools = TOOL_REGISTRY

    if not relevant_tools:
        relevant_tools = TOOL_REGISTRY

    # Offer write tools when the wording clearly asks for a write (retrieval top-k can miss them).
    last_user = next((str(m.content) for m in reversed(messages) if isinstance(m, HumanMessage)), "")
    routed_domain = turn_domain_var.get()
    if routed_domain:
        # Routed turn: offer ONLY the chosen domain's tools (never several domains in one turn).
        relevant_tools = tools_for_domain(TOOL_REGISTRY, routed_domain)
    else:
        relevant_tools = ensure_write_tools(last_user, relevant_tools, TOOL_REGISTRY)
    relevant_tools = drop_live_order_tools(last_user, relevant_tools)

    # Wave C: static replies and forced tool on first agent pass for data questions.
    if isinstance(messages[-1], HumanMessage):
        user_text = str(messages[-1].content)
        static_reply = match_static_reply(user_text)
        if static_reply:
            reply = sanitize_user_response(static_reply)
            return {
                "messages": [AIMessage(content=reply)],
                "final_response": reply,
                "tools_called": state.get("tools_called", []),
            }

        forced = match_data_question(user_text)
        if forced:
            tool_name, forced_args = forced
            uid = user_id_var.get() or "anonymous"
            if uid and uid not in {"anonymous", "-"} and tool_name in _BIND_USERID_TOOLS:
                forced_args.setdefault("userId", uid)
            response = build_forced_tool_call(tool_name, forced_args)
            log_agent_event(
                logger,
                AgentLogEvent.LLM_TOOL_CALLS,
                tools=[tool_name],
                forced=True,
            )
            ai_msg = AIMessage(
                content="",
                additional_kwargs={"tool_calls": response["tool_calls"]},
            )
            return {"messages": [ai_msg], "tools_called": state.get("tools_called", [])}

    # Build message payload
    payload = [{"role": "system", "content": turn_prompt_var.get() or current_system_prompt()}]
    for m in messages:
        if isinstance(m, HumanMessage):
            payload.append({"role": "user", "content": m.content})
        elif isinstance(m, AIMessage):
            d = {"role": "assistant", "content": m.content or ""}
            if m.additional_kwargs.get("tool_calls"):
                d["tool_calls"] = m.additional_kwargs["tool_calls"]
            payload.append(d)
        elif isinstance(m, ToolMessage):
            payload.append({
                "role": "tool",
                "content": m.content,
                "tool_call_id": m.tool_call_id,
                "name": m.name
            })

    log_agent_event(
        logger,
        AgentLogEvent.LLM_REQUEST,
        tool_count=len(relevant_tools),
        message_count=len(payload),
        tools=[t.get("function", {}).get("name") for t in relevant_tools[:8]],
    )

    response = await llm_client.chat(
        messages=payload,
        temperature=0.0,
        tools=relevant_tools,       # ← only top-k relevant tools, not all of them
        tool_choice="auto",
        request_id=trace_id_var.get() or "fin-request",
    )

    if isinstance(response, dict) and response.get("error"):
        if response.get("code") == "TOKEN_BUDGET_EXCEEDED":
            return _build_cap_response(state)
        err_msg = sanitize_user_response(
            response.get("message") or "I ran into an issue processing your request."
        )
        return {
            "messages": [AIMessage(content=err_msg)],
            "final_response": err_msg,
            "tools_called": state.get("tools_called", []),
        }

    uid = user_id_var.get() or "anonymous"
    raw_response = response
    response = coerce_llm_tool_response(
        response,
        relevant_tools,
        default_args={"userId": uid} if uid else None,
    )
    coercion = describe_coercion(raw_response, response)
    if coercion:
        log_agent_event(logger, AgentLogEvent.LLM_TEXT_TOOL_COERCED, **coercion)
        await fin_tracer.record_span(
            trace_id_var.get() or "fin-request",
            "agent.text_tool_coercion",
            input_data=coercion.get("raw_text"),
            output_data=coercion.get("tool_calls"),
            metadata=coercion,
        )

    if isinstance(response, dict) and response.get("tool_calls"):
        log_agent_event(
            logger,
            AgentLogEvent.LLM_TOOL_CALLS,
            tools=[c.get("function", {}).get("name") for c in response["tool_calls"]],
        )
        ai_msg = AIMessage(
            content=response.get("content") or "",
            additional_kwargs={"tool_calls": response["tool_calls"]}
        )
        return {"messages": [ai_msg], "tools_called": state.get("tools_called", [])}

    text = sanitize_user_response(str(response))
    log_agent_event(logger, AgentLogEvent.LLM_TEXT_RESPONSE, preview=text[:200])
    return {"messages": [AIMessage(content=text)], "final_response": text, "tools_called": state.get("tools_called", [])}


# ─── Tools Node (Parallel + Circuit Breaker) ──────────────────────────────────

async def tools_node(state: AgentState) -> Dict[str, Any]:
    """Execute all requested tool calls in parallel with per-call timeout."""
    last_msg = state["messages"][-1]
    tool_calls = last_msg.additional_kwargs.get("tool_calls", [])
    tools_executed = list(state.get("tools_called", []))
    state_write_seen: list[str] = []

    async def run_one(call) -> ToolMessage:
        func = call["function"]
        name = func["name"]
        raw_args = func.get("arguments", "{}")
        args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        uid = user_id_var.get()
        if uid and uid not in {"anonymous", "-"} and name in _BIND_USERID_TOOLS:
            args.setdefault("userId", uid)

        tools_executed.append(name)
        log_agent_event(logger, AgentLogEvent.TOOL_EXECUTE_START, tool=name, args=args)
        if is_write_tool(name):
            # Writes are never run by the loop: propose a HITL action instead.
            if state_write_seen:
                result = deferred_write_result(name)
            else:
                state_write_seen.append(name)
                result = propose_write(
                    name, args, user_id=uid or "", trace_id=trace_id_var.get() or "-"
                )
            trace = trace_id_var.get()
            if trace:
                TOOL_DATA_CACHE.setdefault(trace, {})[name] = _parse_tool_result(result)
            return ToolMessage(tool_call_id=call["id"], content=str(result), name=name)
        try:
            # We no longer need run_in_executor because execute_tool is now async
            # and handles both sync/async tools internally.
            result = await asyncio.wait_for(
                execute_tool(name, args),
                timeout=TOOL_TIMEOUT_SECONDS
            )
        except asyncio.TimeoutError:
            result = json.dumps({"error": f"Tool '{name}' timed out after {TOOL_TIMEOUT_SECONDS}s", "fallback": True})
            log_agent_warning(
                logger,
                AgentLogEvent.TOOL_EXECUTE_ERROR,
                tool=name,
                reason="timeout",
                timeout_seconds=TOOL_TIMEOUT_SECONDS,
            )
        except Exception as e:
            log_agent_error(
                logger,
                AgentLogEvent.TOOL_EXECUTE_ERROR,
                error=e,
                tool=name,
                exc_info=True,
            )
            result = json.dumps({"error": str(e), "fallback": True})

        log_agent_event(
            logger,
            AgentLogEvent.TOOL_EXECUTE_END,
            tool=name,
            result_preview=str(result)[:200],
        )
        trace = trace_id_var.get()
        if trace:
            cached = TOOL_DATA_CACHE.setdefault(trace, {})
            cached[name] = _parse_tool_result(result)
        return ToolMessage(
            tool_call_id=call["id"],
            content=compress(name, str(result)),
            name=name,
        )

    results = await asyncio.gather(*[run_one(c) for c in tool_calls])
    trace = trace_id_var.get()
    turn_tool_data: Dict[str, Any] = {}
    if trace:
        turn_tool_data = dict(TOOL_DATA_CACHE.get(trace, {}))
    return {
        "messages": list(results),
        "tools_called": tools_executed,
        "tool_data": turn_tool_data,
    }


# ─── Routing ──────────────────────────────────────────────────────────────────

def should_continue(state: AgentState) -> str:
    if _turn_cap_reached(state):
        return END
    last = state["messages"][-1]
    if isinstance(last, AIMessage) and last.additional_kwargs.get("tool_calls"):
        return "tools"
    return END


# ─── Graph ────────────────────────────────────────────────────────────────────

def _build_graph():
    wf = StateGraph(AgentState)
    wf.add_node("agent", agent_node)
    wf.add_node("tools", tools_node)
    wf.set_entry_point("agent")
    wf.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    wf.add_edge("tools", "agent")
    return wf.compile()


_graph = _build_graph()


def _parse_tool_result(raw: Any) -> Any:
    """Parse MCP JSON (including double-encoded strings) for widgets and fallback."""
    if raw is None:
        return raw
    payload: Any = raw
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except (json.JSONDecodeError, TypeError, ValueError):
            return unwrap_tool_payload(raw)
    return unwrap_tool_payload(payload)


def _extract_tool_data(messages: list) -> dict:
    """Collect parsed tool outputs from LangGraph ToolMessage entries."""
    tool_data: dict = {}
    for msg in messages:
        if isinstance(msg, ToolMessage) and msg.name and msg.content is not None:
            tool_data[msg.name] = _parse_tool_result(msg.content)
            continue
        msg_type = getattr(msg, "type", None)
        msg_name = getattr(msg, "name", None)
        content = getattr(msg, "content", None)
        if msg_type == "tool" and msg_name and content is not None:
            tool_data[msg_name] = _parse_tool_result(content)
    return tool_data


def _merge_tool_data(final_state: dict, trace_id: str) -> dict:
    """Merge graph state, ToolMessages, and request-scoped cache."""
    merged: dict = dict(final_state.get("tool_data") or {})
    merged.update(_extract_tool_data(final_state.get("messages", [])))
    merged.update(TOOL_DATA_CACHE.pop(trace_id, {}))
    return merged


# ─── Public Interface ─────────────────────────────────────────────────────────

class FinanceAgent:

    async def run(
        self,
        message: str,
        history: List[Dict[str, str]],
        user_id: str,
        session_id: str,
        trace_id: str,
    ) -> AiIntentResponse:
        """
        Process a user message end-to-end and return a structured AiIntentResponse.
        """
        # Set context vars — all tools will read from these
        user_id_var.set(user_id)
        session_id_var.set(session_id)
        trace_id_var.set(trace_id)
        reset_turn_token_budget()

        from shared.guardrail.inbound import check_inbound

        guard = check_inbound(message, user_id, trace_id)
        if guard.blocked:
            blocked_msg = guard.reason or "That request is not permitted."
            return AiIntentResponse(
                message=blocked_msg,
                widgetId=WidgetId.ERROR,
                widgetParams={"error": "GUARDRAIL_BLOCKED", "userId": user_id},
                sessionId=session_id,
                toolsUsed=[],
                traceId=trace_id,
                tokensUsed=0,
            )

        await refresh_system_prompt()
        await fin_tracer.start_chat_trace(
            trace_id,
            user_id=user_id,
            session_id=session_id,
            user_message=message,
            system_prompt=current_system_prompt(),
        )
        await _route_turn(message, history, trace_id)
        log_agent_event(logger, AgentLogEvent.CHAT_START, message_preview=message[:200])

        # Build LangChain message list from session history
        lc_messages: List[BaseMessage] = []
        for msg in history[-settings.AI_HISTORY_MAX_TURNS:]:
            if msg["role"] == "user":
                lc_messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                lc_messages.append(AIMessage(content=msg["content"]))
        lc_messages.append(HumanMessage(content=message))

        initial_state: AgentState = {
            "messages": lc_messages,
            "tools_called": [],
            "final_response": None,
            "tool_data": {},
        }

        try:
            final_state = await _graph.ainvoke(
                initial_state,
                config={"recursion_limit": settings.AI_GRAPH_RECURSION_LIMIT},
            )
        except Exception as e:
            err = str(e)
            if "connection attempts failed" in err.lower() or isinstance(e, OSError):
                log_agent_error(
                    logger,
                    AgentLogEvent.CHAT_ERROR,
                    error=e,
                    reason="network",
                    mcp=settings.MCP_BASE_URL,
                    litellm=settings.LITELLM_BASE_URL,
                    exc_info=True,
                )
            else:
                log_agent_error(
                    logger,
                    AgentLogEvent.CHAT_ERROR,
                    error=e,
                    exc_info=True,
                )
            return AiIntentResponse(
                message=f"I ran into an issue processing your request. Please try again.",
                widgetId=WidgetId.ERROR,
                widgetParams={"error": str(e), "userId": user_id},
                sessionId=session_id,
                toolsUsed=[],
                traceId=trace_id,
                tokensUsed=current_turn_tokens(),
            )

        tools_called = final_state.get("tools_called", [])
        answer = sanitize_user_response(
            final_state.get("final_response") or "I couldn't find a specific answer for that."
        )

        # Collect tool payloads for widgets and LLM-blank fallback.
        tool_data = _merge_tool_data(final_state, trace_id)

        tool_fallback_used = False
        if needs_tool_fallback(answer, tools_called):
            fallback = build_tool_fallback_answer(tools_called, tool_data)
            if fallback:
                answer = fallback
                tool_fallback_used = True

        widget_id, widget_params = resolve_intent(tools_called, user_id, tool_data)

        log_agent_event(
            logger,
            AgentLogEvent.CHAT_COMPLETE,
            tools_called=tools_called,
            widget_id=str(widget_id),
            answer_preview=answer[:200],
            tool_fallback=tool_fallback_used,
            tokens_used=current_turn_tokens(),
            token_limit=settings.AI_MAX_TOKENS_PER_TURN,
        )
        await fin_tracer.end_chat_trace(
            trace_id,
            user_id=user_id,
            session_id=session_id,
            answer=answer,
            tools_called=tools_called,
            widget_id=str(widget_id),
        )
        await fin_tracer.flush()
        schedule_online_eval(
            trace_id=trace_id,
            prompt=message,
            answer=answer,
            tool_data=tool_data,
            tools_called=tools_called,
            routed_domain=turn_domain_var.get(),
            widget_id=str(widget_id),
        )

        return AiIntentResponse(
            message=answer,
            widgetId=widget_id,
            widgetParams=widget_params,
            sessionId=session_id,
            toolsUsed=tools_called,
            traceId=trace_id,
            tokensUsed=current_turn_tokens(),
            routedDomain=turn_domain_var.get(),
        )

    async def run_stream(
        self,
        message: str,
        history: List[Dict[str, str]],
        user_id: str,
        session_id: str,
        trace_id: str,
    ):
        user_id_var.set(user_id)
        session_id_var.set(session_id)
        trace_id_var.set(trace_id)
        reset_turn_token_budget()

        from shared.guardrail.inbound import check_inbound

        guard = check_inbound(message, user_id, trace_id)
        if guard.blocked:
            blocked_msg = guard.reason or "That request is not permitted."
            yield token_event(blocked_msg, trace_id).to_sse()
            yield done_event([], trace_id, session_id, tokens_used=0).to_sse()
            return

        await refresh_system_prompt()
        await fin_tracer.start_chat_trace(
            trace_id,
            user_id=user_id,
            session_id=session_id,
            user_message=message,
            system_prompt=current_system_prompt(),
        )
        await _route_turn(message, history, trace_id)
        log_agent_event(logger, AgentLogEvent.CHAT_START, message_preview=message[:200])

        lc_messages: List[BaseMessage] = []
        for msg in history[-settings.AI_HISTORY_MAX_TURNS:]:
            if msg["role"] == "user":
                lc_messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                lc_messages.append(AIMessage(content=msg["content"]))
        lc_messages.append(HumanMessage(content=message))

        initial_state: AgentState = {
            "messages": lc_messages,
            "tools_called": [],
            "final_response": None,
            "tool_data": {},
        }

        tokens_yielded = False
        tools_called: list[str] = []
        accumulated_tool_data: dict = {}
        final_answer = ""
        tool_data: dict | None = None
        widget_id: str | None = None
        stream_error: str | None = None
        try:
            yield status_event("Thinking…", trace_id).to_sse()
            async for event in with_heartbeat(
                _graph.astream_events(
                    initial_state,
                    version="v1",
                    config={"recursion_limit": settings.AI_GRAPH_RECURSION_LIMIT},
                ),
                interval=10.0,
            ):
                if event is HEARTBEAT:
                    yield SSE_KEEPALIVE
                    continue
                kind = event["event"]
                # Do not stream raw LLM tokens — reasoning/planning must not reach the UI.
                if kind == "on_tool_start":
                    name = event.get("name", "unknown")
                    tools_called.append(name)
                    yield tool_start_event(name, trace_id).to_sse()
                elif kind == "on_tool_end":
                    name = event.get("name", "unknown")
                    yield tool_end_event(name, trace_id).to_sse()
                elif kind == "on_chain_end":
                    final_state = event["data"].get("output")
                    if isinstance(final_state, dict):
                        if final_state.get("tool_data"):
                            accumulated_tool_data.update(final_state["tool_data"])
                        tc = final_state.get("tools_called", [])
                        if tc:
                            tools_called = list(dict.fromkeys(tools_called + tc))
                        if "final_response" in final_state:
                            final_answer = sanitize_user_response(
                                final_state.get("final_response") or ""
                            )
                            tool_data = dict(accumulated_tool_data)
                            tool_data.update(_extract_tool_data(final_state.get("messages", [])))
                            tool_data.update(TOOL_DATA_CACHE.pop(trace_id, {}))
                            active_tools = tc or tools_called
                            if needs_tool_fallback(final_answer, active_tools):
                                fallback = build_tool_fallback_answer(active_tools, tool_data)
                                if fallback:
                                    final_answer = fallback
                            if not tokens_yielded and final_answer:
                                yield token_event(final_answer, trace_id).to_sse()
                                tokens_yielded = True

                            parsed = parse_agent_result(active_tools, user_id, tool_data)
                            widget_id = parsed["widgetId"]
                            yield widget_event(
                                parsed["widgetId"], parsed["widgetParams"],
                                trace_id=trace_id, session_id=session_id
                            ).to_sse()

                            yield done_event(
                                tc or tools_called,
                                trace_id,
                                session_id,
                                tokens_used=current_turn_tokens(),
                            ).to_sse()
        except asyncio.CancelledError:
            yield cancelled_event(trace_id, session_id).to_sse()
            raise
        except Exception as e:
            stream_error = str(e)
            log_agent_error(logger, AgentLogEvent.CHAT_STREAM_ERROR, error=e, exc_info=True)
            yield error_event(stream_error, trace_id, session_id).to_sse()
        finally:
            await fin_tracer.end_chat_trace(
                trace_id,
                user_id=user_id,
                session_id=session_id,
                answer=final_answer,
                tools_called=tools_called,
                widget_id=widget_id,
                error=stream_error,
            )
            await fin_tracer.flush()
            if not stream_error:
                schedule_online_eval(
                    trace_id=trace_id,
                    prompt=message,
                    answer=final_answer,
                    tool_data=tool_data,
                    tools_called=tools_called,
                    routed_domain=turn_domain_var.get(),
                    widget_id=str(widget_id) if widget_id else None,
                )

finance_agent = FinanceAgent()
