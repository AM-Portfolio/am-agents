"""
Sequential multi-step workflows with field maps.

Precedence: static reply → playbook → workflow → forced matcher → retrieve+LLM.
Mutate steps use when=writes_enabled and are skipped unless AI_WRITE_TOOLS_ENABLED.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from shared.observability.agent_log import log_agent_event
from shared.observability.log_events import AgentLogEvent
from shared.observability.logging_setup import get_logger

logger = get_logger("workflows")

WhenClause = Literal["always", "writes_enabled"]


@dataclass
class WorkflowStep:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    map_from: list[dict[str, str]] = field(default_factory=list)
    when: WhenClause = "always"
    # Store result under this key (default = tool). Use for repeated tools.
    result_key: str | None = None


_SUGGEST_BASKET = re.compile(
    r"\b(suggest\s+basket\s+from\s+gainers|basket\s+from\s+top\s+gainers|"
    r"build\s+basket\s+from\s+(nifty\s+)?gainers)\b",
    re.I,
)
_PAPER_PREVIEW = re.compile(
    r"\b(paper\s+trade\s+preview|preview\s+(buy|sell)|"
    r"what\s+would\s+a\s+paper\s+order\s+look\s+like)\b",
    re.I,
)
_PLACE_CONFIRM = re.compile(
    r"\b(confirm\s+place|place\s+paper\s+order)\b",
    re.I,
)
_SYMBOL_RE = re.compile(
    r"\b([A-Z]{2,15})(?:\.(?:NS|BO))?\b",
)
_QTY_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:shares?|qty|units?)?\b", re.I)
_SIDE_BUY = re.compile(r"\bbuy\b", re.I)
_SIDE_SELL = re.compile(r"\bsell\b", re.I)

_STOPWORDS = frozenset({
    "PAPER", "TRADE", "PREVIEW", "ORDER", "LOOK", "LIKE", "WHAT", "WOULD",
    "CONFIRM", "PLACE", "FROM", "TOP", "GAINERS", "BASKET", "BUILD", "SUGGEST",
    "NIFTY", "SENSEX", "BUY", "SELL", "SHARES", "SHARE", "QTY", "UNITS", "UNIT",
})


def path_get(data: Any, path: str) -> Any:
    """Resolve dotted path with optional [n] indexes, e.g. gainers[0].symbol."""
    if not path:
        return data
    cur: Any = data
    # Split on dots but keep [n] attached to segment
    parts = re.split(r"\.", path)
    for part in parts:
        if cur is None:
            return None
        m = re.fullmatch(r"([^\[\]]+)(?:\[(\d+)\])?", part)
        if not m:
            return None
        key, idx = m.group(1), m.group(2)
        if isinstance(cur, dict):
            cur = cur.get(key)
        else:
            return None
        if idx is not None:
            try:
                i = int(idx)
            except ValueError:
                return None
            if not isinstance(cur, (list, tuple)) or i >= len(cur):
                return None
            cur = cur[i]
    return cur


def path_get_from_tool_data(tool_data: dict[str, Any], from_path: str) -> Any:
    """from_path starts with a result key, e.g. get_market_movers.gainers[0].symbol."""
    if not from_path:
        return None
    first, _, rest = from_path.partition(".")
    root = tool_data.get(first)
    if not rest:
        return root
    return path_get(root, rest)


def _extract_gainers_list(movers: Any) -> list[dict[str, Any]]:
    if not isinstance(movers, dict):
        return []
    for key in ("gainers", "topGainers", "data"):
        val = movers.get(key)
        if isinstance(val, list):
            return [x for x in val if isinstance(x, dict)]
        if isinstance(val, dict):
            inner = val.get("gainers") or val.get("items")
            if isinstance(inner, list):
                return [x for x in inner if isinstance(x, dict)]
    return []


def _symbol_from_row(row: dict[str, Any]) -> str | None:
    for k in ("symbol", "tradingSymbol", "ticker", "name"):
        v = row.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip().upper().split(".")[0]
    return None


def parse_paper_trade_intent(user_text: str) -> dict[str, Any]:
    """Extract symbol, qty, side from free text for paper preview / place."""
    text = user_text or ""
    side = "buy"
    if _SIDE_SELL.search(text) and not _SIDE_BUY.search(text):
        side = "sell"
    elif _SIDE_BUY.search(text):
        side = "buy"

    qty = 1.0
    qty_m = _QTY_RE.search(text)
    if qty_m:
        try:
            qty = float(qty_m.group(1))
        except ValueError:
            qty = 1.0

    symbol = "RELIANCE"
    for m in _SYMBOL_RE.finditer(text.upper()):
        cand = m.group(1)
        if cand not in _STOPWORDS:
            symbol = cand
            break

    return {"symbol": symbol, "qty": qty, "side": side}


def _basket_from_gainers_steps(_user_text: str) -> list[WorkflowStep]:
    """Movers → top-3 quotes (expanded) → optional create/add when writes on."""
    return [
        WorkflowStep(tool="get_market_movers", args={"limit": 10}),
        WorkflowStep(tool="__expand_gainer_quotes__"),
        WorkflowStep(
            tool="create_basket",
            args={"name": "Gainers basket"},
            when="writes_enabled",
        ),
        WorkflowStep(tool="__expand_add_basket_items__", when="writes_enabled"),
    ]


def _paper_preview_steps(user_text: str) -> list[WorkflowStep]:
    intent = parse_paper_trade_intent(user_text)
    steps: list[WorkflowStep] = [
        WorkflowStep(
            tool="get_stock_quote",
            args={"symbol": intent["symbol"]},
        ),
    ]
    if _PLACE_CONFIRM.search(user_text):
        steps.append(
            WorkflowStep(
                tool="place_order",
                args={
                    "symbol": intent["symbol"],
                    "qty": intent["qty"],
                    "side": intent["side"],
                },
                when="writes_enabled",
            )
        )
    return steps


def match_workflow(user_text: str) -> tuple[str, list[WorkflowStep]] | None:
    text = (user_text or "").strip()
    if not text:
        return None
    if _SUGGEST_BASKET.search(text):
        return "suggest_basket_from_gainers", _basket_from_gainers_steps(text)
    if _PAPER_PREVIEW.search(text) or _PLACE_CONFIRM.search(text):
        return "paper_trade_preview", _paper_preview_steps(text)
    return None


async def run_workflow(
    workflow_id: str,
    steps: list[WorkflowStep],
    *,
    user_id: str,
    user_text: str = "",
) -> dict[str, Any]:
    """Execute steps sequentially; expand dynamic steps; skip gated mutate tools."""
    import asyncio

    from shared.core.config import settings
    from shared.mcp_ext.tools import _BIND_USERID_TOOLS, _MCP_NAME_ALIASES
    from shared.tools.registry import _TOOL_IMPL, execute_tool
    from shared.tools.tool_index import schema_lookup

    writes_on = bool(settings.AI_WRITE_TOOLS_ENABLED)
    log_agent_event(
        logger,
        AgentLogEvent.WORKFLOW_HIT,
        workflow=workflow_id,
        steps=[s.tool for s in steps],
        writes_enabled=writes_on,
    )

    lookup = schema_lookup()
    timeout = settings.TOOL_TIMEOUT_SECONDS
    tool_data: dict[str, Any] = {}
    tools_called: list[str] = []
    skipped: list[dict[str, str]] = []
    intent = parse_paper_trade_intent(user_text) if workflow_id == "paper_trade_preview" else {}

    async def _exec(name: str, args: dict[str, Any]) -> str:
        mcp_name = _MCP_NAME_ALIASES.get(name, name)
        bound = dict(args)
        if name in _BIND_USERID_TOOLS or mcp_name in _BIND_USERID_TOOLS:
            if user_id and user_id not in {"anonymous", "-"}:
                bound["userId"] = user_id
        schema = lookup.get(name) or lookup.get(mcp_name)
        if schema:
            params = schema.get("function", {}).get("parameters") or {}
            props = params.get("properties") or {}
            if "userId" in props or "user_id" in props:
                if user_id and user_id not in {"anonymous", "-"}:
                    bound["userId"] = user_id
        exec_name = name if name in _TOOL_IMPL else mcp_name
        if exec_name not in _TOOL_IMPL and name not in _TOOL_IMPL:
            return json.dumps({"error": f"tool not available: {name}"})
        try:
            return await asyncio.wait_for(
                execute_tool(name if name in _TOOL_IMPL else exec_name, bound),
                timeout=timeout,
            )
        except Exception as exc:  # noqa: BLE001
            return json.dumps({"error": str(exc), "tool": name})

    def _store(key: str, raw: str, *, tool_name: str | None = None) -> None:
        try:
            tool_data[key] = json.loads(raw) if isinstance(raw, str) else raw
        except (json.JSONDecodeError, TypeError):
            tool_data[key] = raw
        name = tool_name or key
        if name not in tools_called and not name.startswith("__"):
            tools_called.append(name)

    def _basket_id_from(created: Any) -> str | None:
        if not isinstance(created, dict):
            return None
        for k in ("basketId", "id"):
            v = created.get(k)
            if v:
                return str(v)
        data = created.get("data")
        if isinstance(data, dict):
            for k in ("basketId", "id"):
                v = data.get(k)
                if v:
                    return str(v)
        return None

    for step in steps:
        if step.tool == "__expand_gainer_quotes__":
            movers = tool_data.get("get_market_movers") or {}
            rows = _extract_gainers_list(movers)[:3]
            quoted = False
            for n, row in enumerate(rows):
                sym = _symbol_from_row(row)
                if not sym:
                    continue
                raw = await _exec("get_stock_quote", {"symbol": sym})
                _store(f"get_stock_quote_{n}", raw, tool_name="get_stock_quote")
                quoted = True
            if quoted and "get_stock_quote" not in tools_called:
                tools_called.append("get_stock_quote")
            continue

        if step.tool == "__expand_add_basket_items__":
            if not writes_on:
                skipped.append({"tool": "add_basket_item", "reason": "writes_disabled"})
                continue
            if "add_basket_item" not in _TOOL_IMPL:
                skipped.append({"tool": "add_basket_item", "reason": "tool_unavailable"})
                continue
            basket_id = _basket_id_from(tool_data.get("create_basket"))
            if not basket_id:
                skipped.append({"tool": "add_basket_item", "reason": "no_basket_id"})
                continue
            symbols: list[str] = []
            for n in range(3):
                q = tool_data.get(f"get_stock_quote_{n}")
                if isinstance(q, dict):
                    sym = q.get("symbol") or path_get(q, "data.symbol")
                    if isinstance(sym, str) and sym:
                        symbols.append(sym.upper().split(".")[0])
            if not symbols:
                movers = tool_data.get("get_market_movers") or {}
                for row in _extract_gainers_list(movers)[:3]:
                    sym = _symbol_from_row(row)
                    if sym:
                        symbols.append(sym)
            weight = round(100.0 / max(len(symbols), 1), 2)
            for sym in symbols:
                raw = await _exec(
                    "add_basket_item",
                    {"basketId": basket_id, "symbol": sym, "weight": weight},
                )
                _store(f"add_basket_item_{sym}", raw, tool_name="add_basket_item")
            continue

        if step.when == "writes_enabled" and not writes_on:
            skipped.append({"tool": step.tool, "reason": "writes_disabled"})
            continue

        if step.when == "writes_enabled" and step.tool not in _TOOL_IMPL:
            skipped.append({"tool": step.tool, "reason": "tool_unavailable"})
            continue

        args = dict(step.args)
        for mapping in step.map_from:
            from_path = mapping.get("from_path") or mapping.get("from") or ""
            to_arg = mapping.get("to_arg") or mapping.get("to") or ""
            if not from_path or not to_arg:
                continue
            val = path_get_from_tool_data(tool_data, from_path)
            if val is not None:
                args[to_arg] = val

        if step.tool == "place_order" and intent:
            args.setdefault("symbol", intent.get("symbol"))
            args.setdefault("qty", intent.get("qty"))
            args.setdefault("side", intent.get("side"))

        raw = await _exec(step.tool, args)
        key = step.result_key or step.tool
        if key in tool_data and step.result_key is None:
            n = 1
            while f"{key}_{n}" in tool_data:
                n += 1
            key = f"{key}_{n}"
        _store(key, raw, tool_name=step.tool)

    return {
        "workflow": workflow_id,
        "tools_called": tools_called,
        "tool_data": tool_data,
        "skipped": skipped,
        "intent": intent,
    }


def synthesize_workflow_answer(
    workflow_id: str,
    tool_data: dict[str, Any],
    skipped: list[dict[str, str]] | None = None,
    intent: dict[str, Any] | None = None,
) -> str:
    skipped = skipped or []
    intent = intent or {}

    if workflow_id == "suggest_basket_from_gainers":
        movers = tool_data.get("get_market_movers") or {}
        rows = _extract_gainers_list(movers)[:3]
        symbols: list[str] = []
        for n, row in enumerate(rows):
            sym = _symbol_from_row(row)
            q = tool_data.get(f"get_stock_quote_{n}")
            if isinstance(q, dict):
                qs = q.get("symbol") or path_get(q, "data.symbol")
                if isinstance(qs, str) and qs:
                    sym = qs.upper().split(".")[0]
            if sym:
                symbols.append(sym)
        if not symbols:
            return (
                "Could not load market gainers to suggest a basket. "
                "Try again later or ask for Nifty gainers."
            )
        weight = round(100.0 / len(symbols), 1)
        parts = [
            "Suggested basket from today's top gainers "
            f"(equal weight ~{weight}% each): " + ", ".join(symbols) + "."
        ]
        write_skipped = any(s.get("tool") == "create_basket" for s in skipped)
        if write_skipped or "create_basket" not in tool_data:
            parts.append(
                "Open Baskets in the app to create this basket, "
                "or enable write tools to create from chat."
            )
        else:
            created = tool_data.get("create_basket")
            if isinstance(created, dict) and "error" not in created:
                parts.append("Basket create was submitted from chat.")
            elif isinstance(created, dict) and created.get("error"):
                parts.append(f"Basket create failed: {created.get('error')}.")
        return " ".join(parts)

    if workflow_id == "paper_trade_preview":
        symbol = (intent.get("symbol") or "RELIANCE").upper()
        qty = intent.get("qty") or 1
        side = intent.get("side") or "buy"
        quote = tool_data.get("get_stock_quote") or {}
        price = None
        if isinstance(quote, dict) and "error" not in quote:
            price = (
                quote.get("ltp")
                or quote.get("lastPrice")
                or quote.get("price")
                or path_get(quote, "data.ltp")
            )
        parts = [f"Paper trade preview: {side} {qty} {symbol}."]
        if price is not None:
            parts.append(f"Last price: ₹{price}.")
        elif isinstance(quote, dict) and quote.get("error"):
            parts.append(f"Quote unavailable: {quote.get('error')}.")
        else:
            parts.append("Quote loaded for this preview.")
        if any(s.get("tool") == "place_order" for s in skipped):
            parts.append(
                "Order was not placed (write tools disabled). "
                "Say 'confirm place' with writes enabled to submit."
            )
        elif "place_order" in tool_data:
            po = tool_data["place_order"]
            if isinstance(po, dict) and "error" not in po:
                parts.append("Paper order submitted.")
            elif isinstance(po, dict):
                parts.append(f"Place order failed: {po.get('error')}.")
        else:
            parts.append("No order was placed (preview only).")
        return " ".join(parts)

    return json.dumps(tool_data, default=str)[:2000]
