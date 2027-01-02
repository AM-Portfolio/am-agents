"""Turn an LLM write-tool call into a pending HITL action (never executes it)."""
from __future__ import annotations

import json
import re
from typing import Any

from shared.actions.confirm_store import ConfirmActionError, confirm_store

PENDING_STATUS = "pending_confirmation"
_TIER_RE = re.compile(r"\[(T[123])\]")


def write_tool_tiers() -> dict[str, str]:
    """Map every write tool name to its risk tier (from the tool catalog)."""
    from shared.mcp_ext.tools import _MUTATE_TOOLS

    out: dict[str, str] = {}
    for name, desc, _ in _MUTATE_TOOLS:
        m = _TIER_RE.search(desc)
        out[name] = m.group(1) if m else "T3"
    return out


def is_write_tool(name: str) -> bool:
    return name in write_tool_tiers()


def _summary(name: str, args: dict[str, Any]) -> str:
    bits = [f"{k}={v}" for k, v in args.items() if k != "userId" and v not in (None, "")]
    return f"{name.replace('_', ' ')}: " + ", ".join(bits[:6]) if bits else name.replace("_", " ")


def find_paper_portfolio_id(auth_header: str) -> str | None:
    """User's kind=PAPER portfolio id via the portfolio API, using the user's own token."""
    import httpx

    from shared.core.config import settings

    if not auth_header:
        return None
    try:
        r = httpx.get(
            f"{settings.PORTFOLIO_API_BASE_URL}/v1/portfolios/list",
            headers={"Authorization": auth_header},
            timeout=10.0,
        )
        r.raise_for_status()
        data = r.json()
    except Exception:
        return None
    items = data if isinstance(data, list) else (data.get("portfolios") or data.get("data") or [])
    for p in items:
        if isinstance(p, dict) and str(p.get("kind", "")).upper() == "PAPER":
            return str(p.get("id") or p.get("portfolioId") or "") or None
    return None


def propose_write(name: str, args: dict[str, Any], *, user_id: str, trace_id: str) -> str:
    """Store a pending action and return a JSON tool result for the model."""
    from shared.context.request_context import auth_token_var

    # A body userId alone is not identity: a real login token must be present.
    if not user_id or user_id in {"anonymous", "-"} or not (auth_token_var.get() or "").strip():
        return json.dumps(
            {"status": "error", "message": "Sign in is required before the assistant can make changes."}
        )
    tier = write_tool_tiers().get(name, "T3")
    if name == "place_paper_order" and not str(args.get("portfolioId") or "").strip():
        pid = find_paper_portfolio_id(auth_token_var.get() or "")
        if not pid:
            return json.dumps(
                {"status": "error", "message": "No Paper portfolio was found for this user. Ask them to create one first."}
            )
        args = {**args, "portfolioId": pid}
    clean = {k: v for k, v in args.items() if k != "userId"}
    try:
        action = confirm_store.propose(
            user_id=user_id,
            tool_name=name,
            args=clean,
            risk_tier=tier,
            summary=_summary(name, clean),
            trace_id=trace_id,
        )
    except ConfirmActionError as exc:
        return json.dumps({"status": "error", "message": exc.detail})
    return json.dumps(
        {
            "status": PENDING_STATUS,
            "confirmToken": action.confirm_token,
            "riskTier": tier,
            "tool": name,
            "summary": action.summary,
            "args": clean,
            "message": (
                "NOT executed yet. A confirmation card is now shown to the user. "
                "Tell the user to review and press Confirm. Never say the action is done."
            ),
        }
    )


def deferred_write_result(name: str) -> str:
    return json.dumps(
        {
            "status": "deferred",
            "tool": name,
            "message": "Only one change can be confirmed at a time. Ask again after the user confirms the first one.",
        }
    )


def find_pending(tool_data: dict[str, Any] | None) -> dict[str, Any] | None:
    for value in (tool_data or {}).values():
        if isinstance(value, dict) and value.get("status") == PENDING_STATUS:
            return value
    return None
