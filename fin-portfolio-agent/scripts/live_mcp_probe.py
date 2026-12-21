"""Live MCP tool & Upstox session probe (Phase 2.5 + Phase 2b.1).

Usage:
    AM_PROBE_JWT="eyJ..." MCP_BASE_URL="https://am-prod.asrax.in/mcp" python scripts/live_mcp_probe.py
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from shared.context.request_context import auth_token_var, user_id_var
from shared.mcp_ext.client import mcp_client
from shared.mcp_ext.tools import _MCP_NAME_ALIASES, _READ_TOOLS

DEFAULT_REPORT_PATH = Path.home() / ".asrax" / "fin-mcp-tool-probe-report.json"

SAMPLE_ARGS: dict[str, dict[str, Any]] = {
    "get_stock_quote": {"symbol": "RELIANCE"},
    "search_instruments": {"query": "TCS"},
    "get_historical_data": {"symbol": "RELIANCE", "interval": "DAY"},
    "get_holding_detail": {"symbol": "RELIANCE"},
    "get_index_performance": {"indexSymbol": "NIFTY 50"},
    "get_technical_analysis": {"symbol": "RELIANCE"},
    "get_seasonality": {"symbol": "NIFTY 50"},
    "get_market_heatmap": {"indexSymbol": "NIFTY 50"},
    "get_monthly_performance": {"symbol": "TCS"},
    "get_ipo_detail": {"symbol": "SWIGGY"},
    "get_ipo_subscription": {"symbol": "SWIGGY"},
    "get_option_chain": {"symbol": "NIFTY"},
    "get_oi_data": {"symbol": "NIFTY"},
    "get_oi_change": {"symbol": "NIFTY"},
    "get_futures_quote": {"symbol": "NIFTY26DECFUT"},
    "get_company_profile": {"symbol": "INFY"},
    "get_financial_ratios": {"symbol": "TCS"},
    "get_financials": {"symbol": "HDFCBANK"},
    "get_shareholding": {"symbol": "RELIANCE"},
    "get_corporate_actions": {"symbol": "ITC"},
    "get_peers": {"symbol": "ICICIBANK"},
    "calculate_brokerage": {"segment": "EQUITY_DELIVERY", "buyPrice": 1000.0, "sellPrice": 1050.0, "quantity": 10},
    "calculate_margin": {"symbol": "RELIANCE", "side": "BUY", "quantity": 10, "price": 2500.0, "product": "CNC"},
}


async def run_probe() -> dict[str, Any]:
    jwt = (os.getenv("AM_PROBE_JWT") or "").strip()
    if not jwt:
        print("ERROR: Set AM_PROBE_JWT to a real user JWT before running live probe.", file=sys.stderr)
        return {"error": "AM_PROBE_JWT_MISSING"}

    market_url = (os.getenv("MARKET_DATA_BASE_URL") or "").rstrip("/")
    upstox_session: dict[str, Any] = {"checked": False}
    if market_url:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(
                    f"{market_url}/v1/market-data/auth/session",
                    headers={"Authorization": f"Bearer {jwt}"},
                )
                upstox_session = {"checked": True, "status": r.status_code, "body": r.text[:300]}
        except Exception as exc:
            upstox_session = {"checked": True, "error": str(exc)}

    t_auth = auth_token_var.set(f"Bearer {jwt}")
    t_uid = user_id_var.set("probe-user")
    rows: list[dict[str, Any]] = []
    try:
        for tool_name, _, _ in _READ_TOOLS:
            mcp_name = _MCP_NAME_ALIASES.get(tool_name, tool_name)
            args = dict(SAMPLE_ARGS.get(tool_name, {}))
            try:
                res = await mcp_client.call_tool(mcp_name, args)
                text = json.dumps(res, default=str) if not isinstance(res, str) else res
                ok = bool(text) and '"error"' not in text[:160].lower()
                rows.append({"tool": tool_name, "mcp_name": mcp_name, "ok": ok, "sample": text[:200]})
            except Exception as exc:
                rows.append({"tool": tool_name, "mcp_name": mcp_name, "ok": False, "error": str(exc)})
    finally:
        auth_token_var.reset(t_auth)
        user_id_var.reset(t_uid)

    passed = sum(1 for r in rows if r["ok"])
    report = {
        "probed_at": datetime.now(timezone.utc).isoformat(),
        "total": len(rows),
        "passed": passed,
        "pass_rate": round(passed / max(len(rows), 1), 4),
        "upstox_session": upstox_session,
        "known_gaps": [
            "get_futures_quote: no dedicated /v1/market-data/futures route in am-market-data; routes via /v1/market-data/quotes"
        ],
        "results": rows,
    }
    DEFAULT_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    rep = asyncio.run(run_probe())
    print(json.dumps({k: v for k, v in rep.items() if k != "results"}, indent=2))
    raise SystemExit(0 if rep.get("pass_rate", 0) >= 0.95 else 1)
