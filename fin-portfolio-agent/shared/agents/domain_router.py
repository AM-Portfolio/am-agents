"""Step 1 of a routed turn: pick ONE fixed domain for the user's message (no tools, no answer).

Deterministic rules run first (free, instant, priority-ordered); the tool-free ROUTER prompt runs only when
they are unsure. The result is always a member of the closed domain set, or None (then the caller falls back
to the legacy all-domains prompt so a router failure never breaks a chat).
"""
from __future__ import annotations

import contextvars
import re
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from shared.prompts.router import ALLOWED, GENERAL, PRIORITY, parse_router_output, render_router_prompt

# Per-turn state read by the agent node (contextvars propagate into LangGraph nodes like user_id_var does).
turn_domain_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("turn_domain", default=None)
turn_prompt_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("turn_prompt", default=None)

_GREETING = re.compile(r"^\s*(hi|hey|hello|thanks?|thank you|good\s+(morning|afternoon|evening)|howdy)\b[\s!.?]*$", re.I)

# Conservative per-domain cues. Anything not clearly matched goes to the LLM router.
_RULES: dict[str, re.Pattern[str]] = {
    "trade": re.compile(r"^\s*(please\s+)?(buy|sell)\b|\bpaper\s*(trade|order|buy|sell)\b|\brecent (activity|trades?)\b|"
                        r"\b(my|last)\s+(last\s+)?trades?\b|\btrade (history|metrics)\b|\bbrokerage\b|\bunreali[sz]ed\b", re.I),
    "basket": re.compile(r"\bbaskets?\b|\betf (exposure|replication|overlap)\b", re.I),
    "journal": re.compile(r"\bjournal\b|\bmy mistakes\b|\bplan adherence\b|\bmistakes? (do i|i) repeat\b", re.I),
    "portfolio": re.compile(r"\b(my|the)\s+(portfolio|holdings?|positions?|watchlist|dashboard)\b|\bportfolio (summary|overview|value)\b|"
                            r"\b(list|show)\s+(all\s+)?(my\s+)?holdings\b", re.I),
    "analysis": re.compile(r"\bsector allocation\b|\bmarket[- ]cap (split|breakdown|allocation|mix)\b|\btechnical analysis\b|"
                           r"\b(financial )?ratios?\b|\bpeers?\b|\bshareholding\b|\bseasonality\b|\bcompany profile\b", re.I),
    "market": re.compile(r"\b(nifty|sensex|banknifty)\b|\b(quote|ltp)\b|\bgainers\b|\blosers\b|\bheatmap\b|\bipos?\b|"
                         r"\boption chain\b|\bfutures?\b|\bfii\b|\bdii\b|\bholidays?\b|\bmarket (status|movers|news)\b|\bnews\b", re.I),
}


@dataclass(frozen=True)
class Route:
    domain: str | None        # None = could not route (use legacy prompt)
    source: str               # "rules" | "llm" | "fallback"
    latency_s: float
    candidates: tuple[str, ...] = ()


def priority_pick(hits: tuple[str, ...]) -> str | None:
    """Tie-break only: the first hit in PRIORITY order."""
    return hits[0] if hits else None


def route_by_rules(message: str) -> tuple[str | None, tuple[str, ...]]:
    """(domain, all matching domains). Decisive only when exactly ONE domain matches; several matches are a
    semantic question for the LLM router (priority is only its tie-break/fallback)."""
    if _GREETING.match(message or ""):
        return GENERAL, ()
    hits = tuple(d for d in PRIORITY if _RULES[d].search(message or ""))
    return (hits[0] if len(hits) == 1 else None), hits


ChatFn = Callable[..., Awaitable[Any]]


async def route_domain(message: str, history: list[dict[str, str]] | None = None, *,
                       chat: ChatFn | None = None, use_llm: bool = True, request_id: str = "router") -> Route:
    t0 = time.time()
    domain, hits = route_by_rules(message)
    if domain:
        return Route(domain, "rules", round(time.time() - t0, 3), hits)
    if not use_llm or chat is None:
        pick = priority_pick(hits)
        return Route(pick, "priority" if pick else "fallback", round(time.time() - t0, 3), hits)
    convo = ""
    for m in (history or [])[-2:]:
        convo += f'{m.get("role", "user")}: {str(m.get("content", ""))[:300]}\n'
    user = (f"Recent conversation:\n{convo}\n" if convo else "") + f"User message: {message}"
    msgs = [{"role": "system", "content": render_router_prompt(await _template())}, {"role": "user", "content": user}]
    picked = None
    try:
        for attempt in range(2):  # reasoning models sometimes return an empty answer: retry once
            resp = await chat(messages=msgs, temperature=0.0, request_id=f"{request_id}-{attempt}")
            text = resp if isinstance(resp, str) else (resp.get("content") if isinstance(resp, dict) else "") or ""
            picked = parse_router_output(str(text))
            if picked in ALLOWED:
                break
    except Exception:  # noqa: BLE001 - routing must never break a chat
        pick = priority_pick(hits)
        return Route(pick, "priority" if pick else "fallback", round(time.time() - t0, 3), hits)
    if picked not in ALLOWED:
        pick = priority_pick(hits)
        return Route(pick, "priority" if pick else "fallback", round(time.time() - t0, 3), hits)
    return Route(picked, "llm", round(time.time() - t0, 3), hits)


async def _template() -> str:
    from shared.prompts.managed import router_template

    return await router_template()
