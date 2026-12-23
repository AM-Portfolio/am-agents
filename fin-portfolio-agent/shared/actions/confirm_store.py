"""
shared/actions/confirm_store.py — Shared HITL confirm token & idempotency store.

Supports Redis when REDIS_URL is configured (and `redis` package is installed),
with a TTL-aware in-process fallback for local dev / unit tests.
Every confirm token is bound to:
  - user_id (JWT `sub`)
  - risk_tier (T1 / T2 / T3)
  - expires_at (epoch seconds)
  - single-use consumption
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from shared.core.config import settings

logger = logging.getLogger(__name__)

# Portfolio deletion is forbidden by design (Phase 3.4a).
DENYLIST_WRITE_TOOLS = frozenset(
    {
        "delete_portfolio",
        "remove_portfolio",
        "drop_portfolio",
    }
)

# Risk tier -> acceptable OAuth scopes on /api/v1/ai/actions/confirm.
RISK_TIER_SCOPES: dict[str, tuple[str, ...]] = {
    "T1": ("ai:write", "ai:trade:write", "ai:journal:write", "ai:paper:write"),
    "T2": ("ai:basket:write", "ai:portfolio:write", "ai:trade:write"),
    "T3": ("ai:trade:write",),
}


class ConfirmActionError(Exception):
    """Structured error raised during confirm token validation/consumption."""

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


@dataclass
class PendingAction:
    confirm_token: str
    user_id: str
    tool_name: str
    args: dict[str, Any]
    risk_tier: str
    summary: str
    created_at: float
    expires_at: float
    used: bool = False


def record_action_audit(
    *,
    event: str,
    user_id: str,
    trace_id: str,
    confirm_token: str,
    tool_name: str,
    risk_tier: str,
    status: str,
    detail: str | None = None,
) -> dict[str, Any]:
    """Emit structured audit record for HITL lifecycle events."""
    entry: dict[str, Any] = {
        "event": event,
        "userId": user_id,
        "traceId": trace_id,
        "confirmToken": confirm_token,
        "tool": tool_name,
        "riskTier": risk_tier,
        "status": status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if detail:
        entry["detail"] = detail
    logger.warning("HITL_AUDIT %s", json.dumps(entry, default=str))
    return entry


class ConfirmActionStore:
    """Shared confirm-token + idempotency store (Redis if configured, else TTL RAM)."""

    def __init__(self) -> None:
        self._pending: dict[str, PendingAction] = {}
        self._idempotency: dict[str, tuple[float, dict[str, Any]]] = {}
        self._redis = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        url = (settings.REDIS_URL or "").strip()
        if not url:
            return None
        try:
            import redis  # type: ignore

            client = redis.from_url(url, decode_responses=True, socket_timeout=2.0)
            client.ping()
            self._redis = client
            logger.info("ConfirmActionStore connected to Redis")
        except Exception as exc:
            logger.warning("ConfirmActionStore falling back to in-process TTL store: %s", exc)
            self._redis = None
        return self._redis

    def propose(
        self,
        *,
        user_id: str,
        tool_name: str,
        args: dict[str, Any],
        risk_tier: str = "T3",
        summary: str = "",
        ttl_seconds: int | None = None,
        trace_id: str = "-",
    ) -> PendingAction:
        if tool_name in DENYLIST_WRITE_TOOLS:
            raise ConfirmActionError(
                403,
                "FORBIDDEN_TOOL",
                f"Tool '{tool_name}' is permanently disallowed by policy.",
            )
        if risk_tier not in RISK_TIER_SCOPES:
            raise ConfirmActionError(400, "INVALID_RISK_TIER", f"Unknown risk tier: {risk_tier}")

        now = time.time()
        ttl = ttl_seconds if ttl_seconds is not None else settings.CONFIRM_TOKEN_TTL_SECONDS
        token = str(uuid.uuid4())
        action = PendingAction(
            confirm_token=token,
            user_id=user_id,
            tool_name=tool_name,
            args=dict(args),
            risk_tier=risk_tier,
            summary=summary or f"Execute {tool_name}",
            created_at=now,
            expires_at=now + max(1, ttl),
            used=False,
        )

        r = self._get_redis()
        if r is not None:
            r.setex(f"fin:confirm:{token}", max(1, int(ttl) + 60), json.dumps(asdict(action)))
        else:
            self._pending[token] = action

        record_action_audit(
            event="HITL_PROPOSED",
            user_id=user_id,
            trace_id=trace_id,
            confirm_token=token,
            tool_name=tool_name,
            risk_tier=risk_tier,
            status="PROPOSED",
        )
        return action

    def get(self, confirm_token: str) -> PendingAction | None:
        r = self._get_redis()
        if r is not None:
            raw = r.get(f"fin:confirm:{confirm_token}")
            if not raw:
                return None
            return PendingAction(**json.loads(raw))
        return self._pending.get(confirm_token)

    def consume(self, *, confirm_token: str, user_id: str) -> PendingAction:
        action = self.get(confirm_token)
        if action is None:
            raise ConfirmActionError(404, "INVALID_TOKEN", "Confirm token not found.")
        if action.user_id != user_id:
            raise ConfirmActionError(
                403, "FORBIDDEN_FOREIGN_USER", "Confirm token does not belong to this user."
            )
        if action.used:
            raise ConfirmActionError(
                409, "TOKEN_ALREADY_USED", "Confirm token has already been used."
            )
        if time.time() >= action.expires_at:
            raise ConfirmActionError(410, "TOKEN_EXPIRED", "Confirm token has expired.")

        action.used = True
        r = self._get_redis()
        if r is not None:
            r.setex(f"fin:confirm:{confirm_token}", 300, json.dumps(asdict(action)))
        else:
            self._pending[confirm_token] = action
        return action

    def release(self, confirm_token: str) -> None:
        """Make a consumed token usable again (the action failed, so the user may retry)."""
        action = self.get(confirm_token)
        if action is None or not action.used:
            return
        action.used = False
        r = self._get_redis()
        if r is not None:
            ttl = max(60, int(action.expires_at - time.time()) + 60)
            r.setex(f"fin:confirm:{confirm_token}", ttl, json.dumps(asdict(action)))
        else:
            self._pending[confirm_token] = action

    def get_idempotent_result(self, key: str) -> dict[str, Any] | None:
        if not key:
            return None
        r = self._get_redis()
        if r is not None:
            raw = r.get(f"fin:idem:{key}")
            return json.loads(raw) if raw else None
        entry = self._idempotency.get(key)
        if not entry:
            return None
        expires_at, payload = entry
        if time.time() >= expires_at:
            self._idempotency.pop(key, None)
            return None
        return payload

    def set_idempotent_result(
        self, key: str, payload: dict[str, Any], ttl_seconds: int | None = None
    ) -> None:
        if not key:
            return
        ttl = ttl_seconds if ttl_seconds is not None else settings.CONFIRM_IDEMPOTENCY_TTL_SECONDS
        r = self._get_redis()
        if r is not None:
            r.setex(f"fin:idem:{key}", max(1, int(ttl)), json.dumps(payload, default=str))
        else:
            self._idempotency[key] = (time.time() + max(1, ttl), dict(payload))

    def clear(self) -> None:
        self._pending.clear()
        self._idempotency.clear()


confirm_store = ConfirmActionStore()
