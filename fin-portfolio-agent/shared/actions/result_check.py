"""Decide whether a confirmed write tool actually succeeded."""
from __future__ import annotations

import json
from typing import Any, Optional


def _as_obj(result: Any) -> Any:
    if isinstance(result, str):
        try:
            return json.loads(result)
        except (json.JSONDecodeError, ValueError):
            return result
    return result


def tool_failure_message(result: Any) -> Optional[str]:
    """Return a user-facing failure reason, or None when the tool succeeded."""
    obj = _as_obj(result)
    if not isinstance(obj, dict):
        return None
    # Paper/live orders: the OMS answers 201 even when it rejects the order.
    data = obj.get("data") if isinstance(obj.get("data"), dict) else obj
    if str(data.get("status", "")).upper() == "REJECTED":
        reason = data.get("rejectReason") or "rejected"
        pretty = {"MARKET_CLOSED": "the market is closed (paper orders fill only during market hours)"}.get(
            str(reason), str(reason)
        )
        return f"Order rejected: {pretty}."
    if obj.get("ok") is False or obj.get("error"):
        msg = obj.get("message") or obj.get("error") or "The action failed."
        return f"Action failed: {msg}"
    return None
