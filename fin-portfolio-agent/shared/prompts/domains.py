"""Tool -> domain map (single source of truth for runtime routing and evals).

Explicit tools come from the domain prompts' own `Tools:` lines (shared/prompts/system.py); the rest are
classified by name. A tool belongs to exactly one domain, so a routed turn offers only that domain's tools.
"""
from __future__ import annotations

import re

from shared.prompts.system import DOMAIN_TEXT

_TOOLS_LINE = re.compile(r"^Tools:\s*(.+)$", re.M)
TOOL_DOMAIN: dict[str, str] = {}
for _domain, _text in DOMAIN_TEXT.items():
    _m = _TOOLS_LINE.search(_text)
    if _m:
        for _tool in (t.strip() for t in _m.group(1).split(",")):
            if _tool:
                TOOL_DOMAIN[_tool] = _domain

# Not in the domain prompts: classified by name (ordered, first match wins).
_NAME_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"retrieve_financial_knowledge|web_search"), "general"),
    (re.compile(r"basket"), "basket"),
    (re.compile(r"journal|mistake|lesson"), "journal"),
    (re.compile(r"paper_order|place_order|modify_order|cancel_order|order"), "trade"),
    (re.compile(r"trade|activity|pnl|brokerage"), "trade"),
    (re.compile(r"watchlist|holding|portfolio|wallet"), "portfolio"),
    (re.compile(r"allocation|top_movers|technical|ratio|peer|shareholding|seasonality|company_profile|fundamental"),
     "analysis"),
    (re.compile(r"market|quote|index|indices|sector|historical|ipo|option|future|fii|dii|holiday|heatmap|news|"
                r"instrument|corporate|gainer|loser"), "market"),
]


def tool_domain(tool: str) -> str | None:
    if tool in TOOL_DOMAIN:
        return TOOL_DOMAIN[tool]
    for pattern, domain in _NAME_RULES:
        if pattern.search(tool):
            return domain
    return None


def tools_for_domain(tools: list[dict], domain: str) -> list[dict]:
    """Filter OpenAI-style tool specs to one domain."""
    def _name(t: dict) -> str:
        return str((t.get("function") or {}).get("name") or t.get("name") or "")
    return [t for t in tools if tool_domain(_name(t)) == domain]
