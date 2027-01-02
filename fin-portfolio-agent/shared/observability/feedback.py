"""User feedback (thumbs up / down) parsing for /api/v1/ai/feedback."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

MAX_COMMENT_CHARS = 500

_UP = {"up", "thumbs_up", "thumbsup", "like", "good", "positive", "1", "+1", "true"}
_DOWN = {"down", "thumbs_down", "thumbsdown", "dislike", "bad", "negative", "-1", "0", "false"}


@dataclass(frozen=True)
class Feedback:
    trace_id: str
    value: float  # 1.0 = helpful, 0.0 = not helpful
    comment: str | None = None


def _normalise_rating(raw: Any) -> float | None:
    if isinstance(raw, bool):
        return 1.0 if raw else 0.0
    if isinstance(raw, (int, float)):
        if raw > 0:
            return 1.0
        return 0.0
    text = str(raw or "").strip().lower()
    if text in _UP:
        return 1.0
    if text in _DOWN:
        return 0.0
    return None


def parse_feedback(payload: dict[str, Any] | None) -> Feedback | None:
    """Return a Feedback, or None when the payload cannot be scored.

    Accepts ``traceId`` / ``trace_id`` and ``rating`` / ``thumb`` / ``value``.
    """
    if not isinstance(payload, dict):
        return None
    trace_id = str(payload.get("traceId") or payload.get("trace_id") or "").strip()
    if not trace_id or len(trace_id) > 128:
        return None
    raw = None
    for key in ("rating", "thumb", "value"):
        if key in payload and payload[key] is not None:
            raw = payload[key]
            break
    value = _normalise_rating(raw)
    if value is None:
        return None
    comment = payload.get("comment")
    comment = str(comment).strip()[:MAX_COMMENT_CHARS] if comment else None
    return Feedback(trace_id=trace_id, value=value, comment=comment or None)
