"""
Portfolio Analysis FastAPI Server
"""
import os
import sys
import uuid
import logging
import json
import asyncio
from dotenv import load_dotenv

# Path setup: root is parent
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(root_dir)

# Force Portfolio Mode
os.environ["ENABLE_PORTFOLIO_ANALYSIS"] = "true"
os.environ["ENABLE_API_TESTING"] = "false"

load_dotenv(os.path.join(root_dir, ".env"), override=True)

from shared.observability.logging_setup import configure_logging

configure_logging()

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse
from shared.schemas.intent import ChatRequest, AiIntentResponse
from shared.session.store import session_store
from shared.middleware.logging_middleware import LoggingMiddleware
from shared.context.request_context import trace_id_var, user_id_var, session_id_var, auth_token_var
from shared.context.jwt_context import resolve_request_user_id
from shared.agents.finance_agent import finance_agent
from shared.tools.registry import TOOL_REGISTRY
from shared.streaming.events import error_event
from shared.observability.agent_log import log_agent_error, log_agent_event
from shared.observability.log_events import AgentLogEvent
from shared.observability.logging_setup import get_logger

logger = get_logger("api")


def _parse_sse_event(sse_chunk: str) -> dict | None:
    if not sse_chunk.startswith("data:"):
        return None
    raw = sse_chunk[len("data:") :].strip()
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


app = FastAPI(
    title="AM Portfolio Analysis API",
    description="AI-powered financial intelligence for portfolio management",
    version="1.0.0",
)

# Local dev: set CORS_ALLOW_ORIGINS=http://localhost:9000 so the browser app can send
# credentials. Default stays '*' (no credentials) for in-cluster use behind the gateway.
_cors_origins = [o.strip() for o in os.getenv("CORS_ALLOW_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(LoggingMiddleware)


@app.on_event("startup")
async def _log_runtime_config() -> None:
    from shared.core.config import settings
    from shared.observability.langfuse_tracer import start_langfuse_worker

    await start_langfuse_worker()
    log_agent_event(
        logger,
        AgentLogEvent.STARTUP,
        env=settings.AM_AGENT_ENV,
        mcp=settings.MCP_BASE_URL,
        litellm=settings.LITELLM_BASE_URL or "(unset)",
        analysis=os.getenv("ANALYSIS_BASE_URL", "http://localhost:8060"),
        mcp_auth_disabled=settings.MCP_GATEWAY_AUTH_DISABLED,
        langfuse=settings.LANGFUSE_ENABLED,
        prompt=settings.LANGFUSE_PROMPT_NAME,
    )


@app.on_event("shutdown")
async def _shutdown_observability() -> None:
    from shared.observability.langfuse_tracer import stop_langfuse_worker

    await stop_langfuse_worker()


@app.get("/")
async def root():
    return {"message": "Portfolio Analysis API is running. Use /api/v1/ai/chat for agent interaction."}

@app.post("/api/v1/ai/chat", response_model=AiIntentResponse)
async def chat(request: ChatRequest, http_request: Request) -> AiIntentResponse:
    session_id = request.sessionId or str(uuid.uuid4())
    trace_id = trace_id_var.get() or str(uuid.uuid4())
    uid, _jwt_sub = resolve_request_user_id(
        body_user_id=request.userId,
        header_user_id=http_request.headers.get("x-user-id"),
        auth_header=auth_token_var.get() or http_request.headers.get("Authorization", ""),
    )
    user_id_var.set(uid)
    session_id_var.set(session_id)

    history = await session_store.load_history(uid, session_id)
    session_store.append_turn(uid, session_id, "user", request.message)

    try:
        response = await finance_agent.run(
            message=request.message,
            history=history,
            user_id=uid,
            session_id=session_id,
            trace_id=trace_id,
        )
    except Exception as e:
        log_agent_error(
            logger,
            AgentLogEvent.CHAT_ERROR,
            error=e,
            exc_info=True,
            endpoint="/api/v1/ai/chat",
        )
        raise HTTPException(status_code=500, detail=str(e))

    session_store.append_turn(uid, session_id, "assistant", response.message)
    from shared.agents.token_budget import current_turn_tokens

    await session_store.persist_turn(
        uid,
        session_id,
        [
            {"role": "user", "content": request.message, "trace_id": trace_id},
            {
                "role": "assistant",
                "content": response.message,
                "widget_id": response.widgetId,
                "widget_params": response.widgetParams or None,
                "tools_used": response.toolsUsed or None,
                "tokens_used": current_turn_tokens() or None,
                "trace_id": response.traceId,
            },
        ],
    )
    log_agent_event(
        logger,
        AgentLogEvent.CHAT_COMPLETE,
        widget_id=str(response.widgetId),
        tools_used=response.toolsUsed,
        message_preview=(response.message or "")[:200],
    )
    return response


@app.post("/api/v1/ai/chat/stream")
@app.get("/api/v1/ai/chat/stream")
async def chat_stream(
    http_request: Request,
    request: ChatRequest | None = None,
    message: str | None = None,
    user_id: str | None = None,
    session_id: str | None = None,
):
    msg = (request.message if request else message) or ""
    body_uid = (request.userId if request else user_id) or ""
    sid = (request.sessionId if request else session_id) or str(uuid.uuid4())
    tid = trace_id_var.get() or str(uuid.uuid4())
    uid, _jwt_sub = resolve_request_user_id(
        body_user_id=body_uid,
        header_user_id=http_request.headers.get("x-user-id"),
        auth_header=auth_token_var.get() or http_request.headers.get("Authorization", ""),
    )
    user_id_var.set(uid)
    session_id_var.set(sid)

    if not msg:
        raise HTTPException(status_code=400, detail="Missing message parameter")

    history = await session_store.load_history(uid, sid)
    session_store.append_turn(uid, sid, "user", msg)

    async def event_generator():
        assistant_text = ""
        tools_used: list = []
        widget_id = None
        widget_params = None
        try:
            async for sse_chunk in finance_agent.run_stream(
                message=msg,
                history=history,
                user_id=uid,
                session_id=sid,
                trace_id=tid,
            ):
                yield sse_chunk
                event = _parse_sse_event(sse_chunk)
                if not event:
                    continue
                kind = event.get("type")
                if kind == "token" and event.get("content"):
                    assistant_text = event["content"]
                elif kind == "widget":
                    widget_id = event.get("widget_id")
                    widget_params = event.get("widget_params")
                elif kind == "done":
                    tools_used = event.get("tools_used") or []
        except Exception as exc:
            log_agent_error(
                logger,
                AgentLogEvent.CHAT_STREAM_ERROR,
                error=exc,
                exc_info=True,
                endpoint="/api/v1/ai/chat/stream",
            )
            yield error_event(str(exc), tid, sid).to_sse()
            return

        if assistant_text:
            session_store.append_turn(uid, sid, "assistant", assistant_text)
            await session_store.persist_turn(
                uid,
                sid,
                [
                    {"role": "user", "content": msg, "trace_id": tid},
                    {
                        "role": "assistant",
                        "content": assistant_text,
                        "widget_id": widget_id,
                        "widget_params": widget_params,
                        "tools_used": tools_used or None,
                        "trace_id": tid,
                    },
                ],
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Trace-Id": tid,
            "X-Session-Id": sid,
        },
    )


@app.post("/api/v1/ai/feedback")
async def feedback(payload: dict):
    from shared.observability.feedback import parse_feedback
    from shared.observability.langfuse_tracer import fin_tracer

    parsed = parse_feedback(payload)
    if parsed is None:
        # Keep old clients working: accept, but nothing to score.
        logger.info("Feedback not scorable (keys=%s)", sorted(payload.keys()) if isinstance(payload, dict) else [])
        return {"status": "ok", "message": "Feedback received", "recorded": False}
    recorded = await fin_tracer.record_score(
        parsed.trace_id, "user_feedback", parsed.value, comment=parsed.comment
    )
    logger.info("Feedback trace_id=%s value=%s recorded=%s", parsed.trace_id, parsed.value, recorded)
    return {"status": "ok", "message": "Feedback recorded", "recorded": recorded}


@app.post("/api/v1/ai/actions/confirm")
async def confirm_action(payload: dict, request: Request):
    """
    Generic HITL action confirmation endpoint covering risk tiers T1–T3.
    Verifies JWT signature & scope, enforces user ownership, single-use expiry,
    Redis/shared idempotency, and executes the MCP write tool bypassing the LLM.
    """
    from shared.actions.confirm_store import (
        ConfirmActionError,
        RISK_TIER_SCOPES,
        confirm_store,
        record_action_audit,
    )
    from shared.context.jwt_context import JwtVerificationError, verify_confirm_jwt
    from shared.core.config import settings
    from shared.mcp_ext.client import mcp_client
    from shared.actions.result_check import tool_failure_message

    confirm_token = (payload.get("confirmToken") or "").strip()
    if not confirm_token:
        raise HTTPException(status_code=400, detail="Missing confirmToken in payload")

    trace_id = request.headers.get("x-trace-id") or str(uuid.uuid4())
    auth_header = request.headers.get("Authorization", "")

    pending = confirm_store.get(confirm_token)
    risk_tier = pending.risk_tier if pending else "T3"
    required_scopes = RISK_TIER_SCOPES.get(risk_tier, ("ai:trade:write",))

    # 1. Fail-closed JWT signature, exp, sub, and scope verification (never swallowed).
    try:
        verified = verify_confirm_jwt(auth_header, required_scopes=required_scopes)
    except JwtVerificationError as exc:
        record_action_audit(
            event="HITL_REJECTED",
            user_id="unauthenticated",
            trace_id=trace_id,
            confirm_token=confirm_token,
            tool_name=pending.tool_name if pending else "unknown",
            risk_tier=risk_tier,
            status="REJECTED",
            detail=exc.detail,
        )
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    user_id = verified["sub"]

    # 2. Shared idempotency check (keyed per user so users cannot read others' results).
    idempotency_key = (
        request.headers.get("Idempotency-Key") or payload.get("idempotencyKey") or ""
    ).strip()
    # A repeated Confirm for the same token (double click / client retry) replays the first result.
    scoped_idem_key = f"{user_id}:{idempotency_key or 'confirm:' + confirm_token}"
    if scoped_idem_key:
        cached = confirm_store.get_idempotent_result(scoped_idem_key)
        if cached is not None:
            return {**cached, "idempotentReplay": True}

    # 3. Single-use, user-bound, non-expired token consumption.
    try:
        action = confirm_store.consume(confirm_token=confirm_token, user_id=user_id)
    except ConfirmActionError as exc:
        record_action_audit(
            event="HITL_REJECTED",
            user_id=user_id,
            trace_id=trace_id,
            confirm_token=confirm_token,
            tool_name=pending.tool_name if pending else "unknown",
            risk_tier=risk_tier,
            status="REJECTED",
            detail=exc.detail,
        )
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)

    if not settings.AI_WRITE_TOOLS_ENABLED:
        record_action_audit(
            event="HITL_REJECTED",
            user_id=user_id,
            trace_id=trace_id,
            confirm_token=confirm_token,
            tool_name=action.tool_name,
            risk_tier=action.risk_tier,
            status="REJECTED",
            detail="AI_WRITE_TOOLS_ENABLED is false",
        )
        raise HTTPException(status_code=403, detail="Write tools are disabled in this environment")

    record_action_audit(
        event="HITL_CONFIRMED",
        user_id=user_id,
        trace_id=trace_id,
        confirm_token=confirm_token,
        tool_name=action.tool_name,
        risk_tier=action.risk_tier,
        status="CONFIRMED",
    )

    # 4. Execute MCP write tool directly with JWT `sub` as owner (ignore any LLM userId).
    exec_args = {**action.args, "userId": user_id}
    try:
        raw_result = await mcp_client.call_tool(action.tool_name, exec_args)
        try:
            parsed_result = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
        except json.JSONDecodeError:
            parsed_result = {"raw": raw_result}

        record_action_audit(
            event="HITL_EXECUTED",
            user_id=user_id,
            trace_id=trace_id,
            confirm_token=confirm_token,
            tool_name=action.tool_name,
            risk_tier=action.risk_tier,
            status="SUCCESS",
        )
        failure = tool_failure_message(parsed_result)
        if failure:
            # The tool ran but the backend rejected/failed it: say so, and let the user retry.
            confirm_store.release(confirm_token)
            record_action_audit(
                event="HITL_FAILED",
                user_id=user_id,
                trace_id=trace_id,
                confirm_token=confirm_token,
                tool_name=action.tool_name,
                risk_tier=action.risk_tier,
                status="FAILURE",
                detail=failure,
            )
            return {
                "status": "failed",
                "confirmToken": confirm_token,
                "tool": action.tool_name,
                "riskTier": action.risk_tier,
                "traceId": trace_id,
                "message": failure,
                "data": parsed_result,
            }
        response_body = {
            "status": "confirmed",
            "confirmToken": confirm_token,
            "tool": action.tool_name,
            "riskTier": action.risk_tier,
            "traceId": trace_id,
            "message": "Action confirmed and executed successfully.",
            "data": parsed_result,
        }
        if scoped_idem_key:
            confirm_store.set_idempotent_result(scoped_idem_key, response_body)
        return response_body
    except HTTPException:
        raise
    except Exception as exc:
        confirm_store.release(confirm_token)
        logger.error("Failed to execute confirmed action %s: %s", action.tool_name, exc)
        record_action_audit(
            event="HITL_FAILED",
            user_id=user_id,
            trace_id=trace_id,
            confirm_token=confirm_token,
            tool_name=action.tool_name,
            risk_tier=action.risk_tier,
            status="FAILURE",
            detail=str(exc),
        )
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/health")
def health():
    return {"status": "ok", "module": "portfolio_analysis"}

@app.get("/ready")
def ready():
    tool_names = [t["function"]["name"] for t in TOOL_REGISTRY]
    return {
        "status": "ready",
        "tools_registered": len(tool_names),
        "tools": tool_names,
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8101)

