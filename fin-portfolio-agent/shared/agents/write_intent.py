"""Make sure write tools are offered when the user's wording clearly asks for a write.

Tool retrieval keeps only the top-k tools by similarity. A plain "buy 2 TCS" does
not rank ``place_paper_order`` in the top 10, so the model wrongly says it has no
order tool. Writes still go through the HITL confirm card.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence

from shared.core.config import settings

_INTENTS = [
    (re.compile(r"\b(buy|sell|purchase|short|paper\s*trade|paper\s*order)\b", re.I), ("place_paper_order",)),
    (re.compile(r"\bjournal\b", re.I), ("create_journal_entry", "update_journal_entry")),
    (re.compile(r"\bwatch\s*-?list\b", re.I), ("create_watchlist", "add_watchlist_item")),
    (re.compile(r"\bbasket\b", re.I), ("create_basket_draft", "update_basket_draft")),
]


def _name(tool: Dict[str, Any]) -> str:
    return (tool.get("function") or {}).get("name", "")


def ensure_write_tools(
    user_message: str,
    tools: Sequence[Dict[str, Any]],
    registry: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Return ``tools`` plus any write tool the message's wording calls for."""
    result = list(tools)
    if not settings.AI_WRITE_TOOLS_ENABLED or not user_message:
        return result
    have = {_name(t) for t in result}
    by_name = {_name(t): t for t in registry}
    for pattern, names in _INTENTS:
        if pattern.search(user_message):
            for n in names:
                if n not in have and n in by_name:
                    result.append(by_name[n])
                    have.add(n)
    return result


_LIVE_ORDER_TOOLS = {
    "place_order", "modify_order", "cancel_order",
    # Real-money basket orders: a plain "create a basket" should only save a draft.
    "create_basket", "add_basket_item", "remove_basket_item", "create_portfolio_from_basket",
}
_LIVE_WORDS = re.compile(r"\b(live|real|real[- ]money|broker|demat|actual)\b", re.I)


def drop_live_order_tools(
    user_message: str, tools: Sequence[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """Hide real-money OMS tools unless the user explicitly asks for a live order.

    A plain "buy 2 TCS" must never reach a real-money order card.
    """
    if _LIVE_WORDS.search(user_message or ""):
        return list(tools)
    return [t for t in tools if _name(t) not in _LIVE_ORDER_TOOLS]
