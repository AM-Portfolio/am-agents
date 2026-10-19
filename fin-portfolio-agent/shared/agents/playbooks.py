"""
Fixed multi-step fan-out playbooks for common chat intents.

Precedence: static reply → playbook → workflow → forced matcher → retrieve+LLM.
"""
from __future__ import annotations

import json
import re
from typing import Any

from shared.observability.agent_log import log_agent_event
from shared.observability.log_events import AgentLogEvent
from shared.observability.logging_setup import get_logger

logger = get_logger("playbooks")

# phrase → (playbook_id, list of agent tool names)
_PORTFOLIO_OVERVIEW = re.compile(
    r"\b(portfolio\s+overview|overview\s+of\s+my\s+portfolio|"
    r"full\s+portfolio\s+(summary|view)|how\s+is\s+my\s+portfolio|"
    r"portfolio\s+at\s+a\s+glance)\b",
    re.I,
)
_TRADING_SNAPSHOT = re.compile(
    r"\b(trading\s+snapshot|trade\s+snapshot|recent\s+trades?\s+and\s+(pnl|p&l)|"
    r"trading\s+summary|my\s+trading\s+overview)\b",
    re.I,
)
_MARKET_PULSE = re.compile(
    r"\b(market\s+pulse|indices\s+and\s+movers|index\s+and\s+movers|"
    r"market\s+overview\s+with\s+movers)\b",
    re.I,
)
_MY_PERFORMANCE = re.compile(
    r"\b(my\s+performance|how\s+am\s+i\s+doing(\s+today)?|"
    r"my\s+portfolio\s+performance)\b",
    re.I,
)
_ALLOCATION_VIEW = re.compile(
    r"\b(allocation\s+view|sector\s+and\s+market\s+cap|"
    r"market\s+cap\s+and\s+sector|my\s+allocation\s+breakdown)\b",
    re.I,
)

PLAYBOOKS: dict[str, list[str]] = {
    "portfolio_overview": [
        "get_portfolio_summary",
        "get_holdings_list",
        "get_sector_allocation",
    ],
    "trading_snapshot": [
        "get_recent_activity",
        "get_unrealised_pnl",
    ],
    "market_pulse": [
        "get_indices_data",
        "get_market_movers",
    ],
    "my_performance": [
        "get_portfolio_summary",
        "get_top_movers",
    ],
    "allocation_view": [
        "get_sector_allocation",
        "get_market_cap_allocation",
    ],
}


def match_playbook(user_text: str) -> tuple[str, list[str]] | None:
    text = (user_text or "").strip()
    if not text:
        return None
    if _PORTFOLIO_OVERVIEW.search(text):
        return "portfolio_overview", list(PLAYBOOKS["portfolio_overview"])
    if _TRADING_SNAPSHOT.search(text):
        return "trading_snapshot", list(PLAYBOOKS["trading_snapshot"])
    if _MARKET_PULSE.search(text):
        return "market_pulse", list(PLAYBOOKS["market_pulse"])
    if _MY_PERFORMANCE.search(text):
        return "my_performance", list(PLAYBOOKS["my_performance"])
    if _ALLOCATION_VIEW.search(text):
        return "allocation_view", list(PLAYBOOKS["allocation_view"])
    return None


async def run_playbook(
    playbook_id: str,
    tool_names: list[str],
    *,
    user_id: str,
) -> dict[str, Any]:
    """
    Execute playbook tools in parallel via execute_tool; return combined payload.
    """
    import asyncio

    from shared.core.config import settings
    from shared.mcp_ext.tools import _BIND_USERID_TOOLS, _MCP_NAME_ALIASES
    from shared.tools.registry import _TOOL_IMPL, execute_tool
    from shared.tools.tool_index import schema_lookup

    log_agent_event(
        logger,
        AgentLogEvent.PLAYBOOK_HIT,
        playbook=playbook_id,
        tools=tool_names,
    )

    lookup = schema_lookup()
    timeout = settings.TOOL_TIMEOUT_SECONDS

    async def _one(name: str) -> tuple[str, str]:
        mcp_name = _MCP_NAME_ALIASES.get(name, name)
        args: dict[str, Any] = {}
        if name in _BIND_USERID_TOOLS or mcp_name in _BIND_USERID_TOOLS:
            if user_id and user_id not in {"anonymous", "-"}:
                args["userId"] = user_id
        schema = lookup.get(name) or lookup.get(mcp_name)
        if schema:
            params = schema.get("function", {}).get("parameters") or {}
            props = params.get("properties") or {}
            if "userId" in props or "user_id" in props:
                if user_id and user_id not in {"anonymous", "-"}:
                    args["userId"] = user_id
        exec_name = name if name in _TOOL_IMPL else mcp_name
        if exec_name not in _TOOL_IMPL and name not in _TOOL_IMPL:
            return name, json.dumps({"error": f"tool not available: {name}"})
        try:
            result = await asyncio.wait_for(
                execute_tool(name if name in _TOOL_IMPL else exec_name, args),
                timeout=timeout,
            )
        except Exception as exc:  # noqa: BLE001
            result = json.dumps({"error": str(exc), "tool": name})
        return name, result

    pairs = await asyncio.gather(*[_one(n) for n in tool_names])
    tool_data = {name: _safe_parse(raw) for name, raw in pairs}
    return {
        "playbook": playbook_id,
        "tools_called": tool_names,
        "tool_data": tool_data,
    }


def _safe_parse(raw: str) -> Any:
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except (json.JSONDecodeError, TypeError):
        return raw


def synthesize_playbook_answer(playbook_id: str, tool_data: dict[str, Any]) -> str:
    """Deterministic short summary when we skip a second LLM round for playbooks."""
    if playbook_id == "portfolio_overview":
        summary = tool_data.get("get_portfolio_summary") or {}
        holdings = tool_data.get("get_holdings_list") or {}
        sectors = tool_data.get("get_sector_allocation") or {}
        parts = ["Here is your portfolio overview based on live data."]
        if isinstance(summary, dict) and "error" not in summary:
            tv = summary.get("totalValue") or summary.get("currentValue")
            if tv is not None:
                parts.append(f"Total / current value: ₹{tv}.")
            pnl = summary.get("totalGainLoss") or summary.get("unrealisedPnL")
            if pnl is not None:
                parts.append(f"Unrealised P&L: ₹{pnl}.")
        if isinstance(holdings, dict) and holdings.get("error"):
            parts.append(f"Holdings: {holdings.get('error')}")
        elif holdings:
            parts.append("Holdings and sector allocation were loaded for this view.")
        if isinstance(sectors, dict) and sectors.get("error"):
            parts.append(f"Sectors: {sectors.get('error')}")
        return " ".join(parts)

    if playbook_id == "trading_snapshot":
        activity = tool_data.get("get_recent_activity") or {}
        pnl = tool_data.get("get_unrealised_pnl") or {}
        parts = ["Trading snapshot:"]
        if isinstance(activity, dict):
            count = activity.get("count")
            if count is not None:
                parts.append(f"{count} recent activities.")
            if activity.get("error"):
                parts.append(str(activity["error"]))
        if isinstance(pnl, dict) and "error" not in pnl:
            up = pnl.get("unrealisedPnL")
            if up is not None:
                parts.append(f"Unrealised P&L: ₹{up}.")
        return " ".join(parts)

    if playbook_id == "market_pulse":
        indices = tool_data.get("get_indices_data") or {}
        movers = tool_data.get("get_market_movers") or {}
        parts = ["Market pulse:"]
        if isinstance(indices, dict) and "error" not in indices:
            parts.append("Index levels loaded.")
        elif isinstance(indices, dict) and indices.get("error"):
            parts.append(f"Indices: {indices.get('error')}")
        if isinstance(movers, dict) and "error" not in movers:
            parts.append("Market movers loaded.")
        elif isinstance(movers, dict) and movers.get("error"):
            parts.append(f"Movers: {movers.get('error')}")
        return " ".join(parts)

    if playbook_id == "my_performance":
        summary = tool_data.get("get_portfolio_summary") or {}
        movers = tool_data.get("get_top_movers") or {}
        parts = ["Your performance snapshot:"]
        if isinstance(summary, dict) and "error" not in summary:
            tv = summary.get("totalValue") or summary.get("currentValue")
            if tv is not None:
                parts.append(f"Portfolio value: ₹{tv}.")
            pnl = summary.get("totalGainLoss") or summary.get("unrealisedPnL")
            if pnl is not None:
                parts.append(f"Unrealised P&L: ₹{pnl}.")
        if isinstance(movers, dict) and "error" not in movers:
            parts.append("Your top movers were loaded.")
        elif isinstance(movers, dict) and movers.get("error"):
            parts.append(f"Movers: {movers.get('error')}")
        return " ".join(parts)

    if playbook_id == "allocation_view":
        sectors = tool_data.get("get_sector_allocation") or {}
        caps = tool_data.get("get_market_cap_allocation") or {}
        parts = ["Allocation view:"]
        if isinstance(sectors, dict) and "error" not in sectors:
            parts.append("Sector allocation loaded.")
        elif isinstance(sectors, dict) and sectors.get("error"):
            parts.append(f"Sectors: {sectors.get('error')}")
        if isinstance(caps, dict) and "error" not in caps:
            parts.append("Market-cap mix loaded.")
        elif isinstance(caps, dict) and caps.get("error"):
            parts.append(f"Market cap: {caps.get('error')}")
        return " ".join(parts)

    return json.dumps(tool_data, default=str)[:2000]
