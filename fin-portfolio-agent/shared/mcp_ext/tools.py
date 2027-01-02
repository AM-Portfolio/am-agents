"""
shared/mcp/tools.py - Registers MCP read tools into TOOL_REGISTRY.
Read tools always registered. Mutate tools only when AI_WRITE_TOOLS_ENABLED=true.
"""

from __future__ import annotations
import logging
from shared.mcp_ext.client import mcp_client
from shared.core.config import settings

logger = logging.getLogger(__name__)

# Agent registry name → live MCP tool name (catalog drift).
_MCP_NAME_ALIASES = {
    "get_holdings_list": "get_holdings",
}

# MCP tool execution often runs off the SSE request thread, so UserContext is empty
# and AM_DEFAULT_USER=user1 wins. Send JWT sub as userId; MCP prefers JWT when present.
_BIND_USERID_TOOLS = frozenset(
    {
        "get_portfolio_summary",
        "get_holdings",
        "get_holdings_list",
        "get_holding_detail",
        "get_portfolio_overviews",
        "get_portfolio_by_id",
        "get_portfolio_advanced_analytics",
        "get_sector_allocation",
        "get_top_movers",
        "get_market_cap_allocation",
        "get_recent_activity",
        "get_trade_history",
        "get_unrealised_pnl",
        "filter_trades",
        "get_trades_by_date_range",
        "get_trade_metrics",
        "get_trade_portfolio_summaries",
        "get_basket_opportunities",
        "get_basket_exposure",
        "get_basket_allocations",
        "get_basket_preview",
        "get_journal_entries",
        "get_journal_summary",
        "get_mistake_summary",
        "get_journal_lessons",
        "get_journal_adherence",
        "get_journal_report_card",
        # Phase 3.7: EVERY write tool binds userId = JWT sub (ignores LLM userId)
        "create_watchlist",
        "add_watchlist_item",
        "remove_watchlist_item",
        "create_journal_entry",
        "update_journal_entry",
        "place_paper_order",
        "rename_portfolio",
        "add_portfolio_holding",
        "update_portfolio_holding",
        "remove_portfolio_holding",
        "create_basket_draft",
        "update_basket_draft",
        "place_order",
        "modify_order",
        "cancel_order",
        "create_portfolio_from_basket",
        "create_basket",
        "add_basket_item",
        "remove_basket_item",
        "rebalance_basket",
    }
)

# MCP names (after alias) that require user JWT — shared with McpClient.
USER_SCOPED_MCP_READ_TOOLS = frozenset(
    name for name in _BIND_USERID_TOOLS if name != "get_holdings_list"
)

# Names that exist on am-mcp-server @Tool catalog (read). Used by alignment tests.
MCP_CATALOG_READ_TOOLS = frozenset(
    {
        "get_portfolio_summary",
        "get_holdings",
        "get_holding_detail",
        "get_portfolio_overviews",
        "get_portfolio_by_id",
        "get_portfolio_advanced_analytics",
        "get_market_movers",
        "get_stock_quote",
        "get_indices_data",
        "search_instruments",
        "get_historical_data",
        "get_sector_performance",
        "get_recent_activity",
        "get_trade_history",
        "get_unrealised_pnl",
        "filter_trades",
        "get_trades_by_date_range",
        "get_trade_metrics",
        "get_trade_portfolio_summaries",
        "get_sector_allocation",
        "get_top_movers",
        "get_market_cap_allocation",
        "get_basket_opportunities",
        "get_basket_exposure",
        "get_basket_allocations",
        "get_basket_preview",
        "calculate_basket_quantities",
        "get_journal_entries",
        "get_journal_summary",
        "get_mistake_summary",
        "get_journal_lessons",
        "get_journal_adherence",
        "get_journal_report_card",
        # Phase 2b Wave M1 (10)
        "get_index_performance",
        "get_available_indices",
        "get_technical_analysis",
        "get_seasonality",
        "get_market_heatmap",
        "get_monthly_performance",
        "get_ipo_list",
        "get_ipo_detail",
        "get_ipo_subscription",
        "get_ipo_calendar",
        # Phase 2b Wave M2 (4)
        "get_option_chain",
        "get_oi_data",
        "get_oi_change",
        "get_futures_quote",
        # Phase 2b Wave M3 (9)
        "get_fii_dii_flows",
        "get_market_status",
        "get_market_holidays",
        "get_company_profile",
        "get_financial_ratios",
        "get_financials",
        "get_shareholding",
        "get_corporate_actions",
        "get_peers",
        # Phase 2b Wave M4 compute calculators (2)
        "calculate_brokerage",
        "calculate_margin",
    }
)

# Contract-pack tool name prefixes safe for Fin AI (dig-auth packs). Not QA/admin.
FINANCE_CONTRACT_PREFIXES = (
    "api_am_portfolio_",
    "api_am_market_data_",
    "api_am_trade_management_service_",
    "api_am_analysis_",
    "api_am_user_platform_",
    "api_am_oms_",
)

# Phantom names removed from agent registry until MCP implements them (Wave 2).
PHANTOM_AGENT_TOOLS = frozenset(
    {
        "get_basket_list",
        "get_basket_details",
        "get_benchmark_comparison",
        "get_fund_details",
        "analyze_etf_overlap",
        "count_etfs",
        "get_risk_metrics",
        "get_performance_chart",
    }
)


def bound_mcp_user_id() -> str:
    from shared.context.jwt_context import bearer_token, jwt_subject
    from shared.context.request_context import auth_token_var, user_id_var

    token = bearer_token(auth_token_var.get() or "")
    uid = jwt_subject(token) if token else None
    if uid:
        return uid
    ctx = (user_id_var.get() or "").strip()
    if ctx and ctx not in {"anonymous", "-"}:
        return ctx
    return ""


def bind_mcp_tool_args(name: str, mcp_name: str, args: dict) -> dict:
    out = dict(args)
    if name in _BIND_USERID_TOOLS or mcp_name in _BIND_USERID_TOOLS:
        uid = bound_mcp_user_id()
        if uid:
            out["userId"] = uid
        else:
            out.pop("userId", None)
    return out


def _mcp_tool(name: str):
    async def _impl(**kwargs) -> str:
        mcp_name = _MCP_NAME_ALIASES.get(name, name)
        args = bind_mcp_tool_args(name, mcp_name, kwargs)
        return await mcp_client.call_tool(mcp_name, args)

    _impl.__name__ = name
    return _impl


_READ_TOOLS = [
    (
        "get_portfolio_summary",
        "[portfolio] Summary of the user's portfolio: total value, P&L, day change. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "get_holdings_list",
        "[portfolio] List all holdings with quantities and values. [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "portfolioId": {"type": "string"},
            },
            "required": ["userId"],
        },
    ),
    (
        "get_holding_detail",
        "[portfolio] Detailed info for one holding by symbol. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}, "symbol": {"type": "string"}},
            "required": ["userId", "symbol"],
        },
    ),
    (
        "get_portfolio_overviews",
        "[portfolio] Overview cards for all portfolios owned by the user. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "get_portfolio_by_id",
        "[portfolio] Fetch one portfolio by UUID. [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "portfolioId": {"type": "string"},
            },
            "required": ["userId", "portfolioId"],
        },
    ),
    (
        "get_portfolio_advanced_analytics",
        "[portfolio] Advanced analytics for a portfolio (optional date range). [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "portfolioId": {"type": "string"},
                "fromDate": {"type": "string"},
                "toDate": {"type": "string"},
            },
            "required": ["userId", "portfolioId"],
        },
    ),
    (
        "get_market_movers",
        "[market] Market-wide / index top gainers and losers (Nifty, Sensex). NOT the user's portfolio. [read]",
        {
            "type": "object",
            "properties": {
                "type": {"type": "string", "description": "GAINERS or LOSERS"},
                "limit": {"type": "integer", "default": 10},
                "indexSymbol": {"type": "string", "description": "e.g. NIFTY 50"},
            },
            "required": [],
        },
    ),
    (
        "get_stock_quote",
        "[market] Live quote (LTP) for an NSE symbol e.g. RELIANCE, TCS. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_indices_data",
        "[market] Latest index levels (NIFTY, SENSEX, BANKNIFTY). [read]",
        {
            "type": "object",
            "properties": {
                "symbols": {
                    "type": "string",
                    "description": "Comma-separated, optional",
                }
            },
            "required": [],
        },
    ),
    (
        "search_instruments",
        "[market] Search stocks/ETFs by company name or partial symbol. [read]",
        {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    ),
    (
        "get_historical_data",
        "[market] Historical OHLCV for a symbol (DAY/WEEK/MONTH). [read]",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "interval": {"type": "string"},
                "fromDate": {"type": "string"},
                "toDate": {"type": "string"},
            },
            "required": ["symbol"],
        },
    ),
    (
        "get_sector_performance",
        "[market] Market sector performance for an index (not the user's book). [read]",
        {
            "type": "object",
            "properties": {
                "indexSymbol": {"type": "string"},
                "timeFrame": {"type": "string"},
            },
            "required": [],
        },
    ),
    (
        "get_recent_activity",
        "[trade] Recent buys/sells and transactions, newest first. [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["userId"],
        },
    ),
    (
        "get_trade_history",
        "[trade] Full transaction history for a specific stock symbol. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}, "symbol": {"type": "string"}},
            "required": ["userId", "symbol"],
        },
    ),
    (
        "get_unrealised_pnl",
        "[trade] Unrealised P&L for the user's open positions. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "filter_trades",
        "[trade] Filter trades by symbol/status/portfolio. [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "symbol": {"type": "string"},
                "status": {"type": "string"},
                "portfolioId": {"type": "string"},
            },
            "required": ["userId"],
        },
    ),
    (
        "get_trades_by_date_range",
        "[trade] Trades between fromDate and toDate (YYYY-MM-DD). [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "fromDate": {"type": "string"},
                "toDate": {"type": "string"},
                "portfolioId": {"type": "string"},
            },
            "required": ["userId", "fromDate", "toDate"],
        },
    ),
    (
        "get_trade_metrics",
        "[trade] Aggregate trade metrics for a trade portfolio. [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "portfolioId": {"type": "string"},
            },
            "required": ["userId", "portfolioId"],
        },
    ),
    (
        "get_trade_portfolio_summaries",
        "[trade] Summary cards for a trade portfolio. [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "portfolioId": {"type": "string"},
            },
            "required": ["userId", "portfolioId"],
        },
    ),
    (
        "get_sector_allocation",
        "[analysis] Sector breakdown of THIS user's portfolio (IT, Banking, etc.). NOT market sectors. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "get_top_movers",
        "[analysis] Top gainers/losers in THIS user's portfolio by P&L. NOT Nifty/market movers. [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "timeFrame": {"type": "string"},
            },
            "required": ["userId"],
        },
    ),
    (
        "get_market_cap_allocation",
        "[analysis] Large/mid/small cap breakdown of the user's portfolio. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "get_basket_opportunities",
        "[basket] Find ETF basket opportunities matching the user's holdings. [read]",
        {
            "type": "object",
            "properties": {
                "portfolioId": {"type": "string"},
                "etfQuery": {"type": "string"},
                "userId": {"type": "string"},
            },
            "required": ["portfolioId"],
        },
    ),
    (
        "get_basket_exposure",
        "[basket] Cumulative stock/sector exposure across direct and ETF holdings. [read]",
        {
            "type": "object",
            "properties": {
                "portfolioId": {"type": "string"},
                "userId": {"type": "string"},
            },
            "required": ["portfolioId"],
        },
    ),
    (
        "get_basket_allocations",
        "[basket] Direct vs indirect (ETF) portfolio allocation breakdown. [read]",
        {
            "type": "object",
            "properties": {
                "portfolioId": {"type": "string"},
                "userId": {"type": "string"},
            },
            "required": ["portfolioId"],
        },
    ),
    (
        "get_basket_preview",
        "[basket] Preview ETF basket composition and weights vs user holdings. Call before calculate_basket_quantities. [read]",
        {
            "type": "object",
            "properties": {
                "etfIsin": {"type": "string"},
                "portfolioId": {"type": "string"},
                "userId": {"type": "string"},
            },
            "required": ["etfIsin", "portfolioId"],
        },
    ),
    (
        "calculate_basket_quantities",
        "[basket] Calculate share quantities for an investment amount using opportunityJson from get_basket_preview. [read]",
        {
            "type": "object",
            "properties": {
                "investmentAmount": {"type": "number"},
                "opportunityJson": {"type": "string"},
            },
            "required": ["investmentAmount", "opportunityJson"],
        },
    ),
    (
        "get_journal_entries",
        "[journal] List the user's trade journal entries with optional filters. [read]",
        {
            "type": "object",
            "properties": {
                "userId": {"type": "string"},
                "symbol": {"type": "string"},
                "status": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["userId"],
        },
    ),
    (
        "get_journal_summary",
        "[journal] Summary metrics across the user's trade journal. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "get_mistake_summary",
        "[journal] Recurring trading mistakes analysis from the user's journal. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "get_journal_lessons",
        "[journal] Lessons learned recorded in the user's trade journal. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "get_journal_adherence",
        "[journal] Plan adherence metrics for the user's trade journal. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    (
        "get_journal_report_card",
        "[journal] Overall trade journal report card for the user. [read]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}},
            "required": ["userId"],
        },
    ),
    # ── Phase 2b Wave M1: Indices, Technicals, IPOs ───────────────────────────
    (
        "get_index_performance",
        "[market] Index performance metrics (e.g. NIFTY 50, NIFTY BANK). Informational only; no buy/sell advice. [read]",
        {
            "type": "object",
            "properties": {
                "indexSymbol": {"type": "string"},
                "timeFrame": {"type": "string"},
            },
            "required": ["indexSymbol"],
        },
    ),
    (
        "get_available_indices",
        "[market] List all supported Indian market indices. [read]",
        {"type": "object", "properties": {}, "required": []},
    ),
    (
        "get_technical_analysis",
        "[market] Technical indicators (RSI, MACD, MAs) for a symbol. Informational only; no buy/sell advice. [read]",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "interval": {"type": "string"},
            },
            "required": ["symbol"],
        },
    ),
    (
        "get_seasonality",
        "[market] Historical monthly seasonality for a stock or index. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_market_heatmap",
        "[market] Market sector and constituent heatmap for an index. [read]",
        {
            "type": "object",
            "properties": {"indexSymbol": {"type": "string"}},
            "required": [],
        },
    ),
    (
        "get_monthly_performance",
        "[market] Monthly return breakdown for a stock or index. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_ipo_list",
        "[market] List open, upcoming, and recently closed Indian IPOs. [read]",
        {
            "type": "object",
            "properties": {"status": {"type": "string"}},
            "required": [],
        },
    ),
    (
        "get_ipo_detail",
        "[market] Detailed IPO price band, lot size, and dates for a symbol. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_ipo_subscription",
        "[market] IPO subscription demand (QIB/NII/Retail) for an IPO symbol. [read]",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "openDate": {"type": "string"},
            },
            "required": ["symbol"],
        },
    ),
    (
        "get_ipo_calendar",
        "[market] Upcoming IPO calendar dates (open, close, listing). [read]",
        {"type": "object", "properties": {}, "required": []},
    ),
    # ── Phase 2b Wave M2: Options & Futures ───────────────────────────────────
    (
        "get_option_chain",
        "[market] NSE option chain (CE/PE strikes, LTP, OI, IV) for an underlying symbol. [read]",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "expiryDate": {"type": "string"},
            },
            "required": ["symbol"],
        },
    ),
    (
        "get_oi_data",
        "[market] Open Interest (OI) distribution for an F&O symbol. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_oi_change",
        "[market] Change in Open Interest (buildup / unwinding) for an F&O symbol. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_futures_quote",
        "[market] Futures quote via live quotes fallback for a futures symbol. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    # ── Phase 2b Wave M3: Flows, Calendar, Fundamentals ───────────────────────
    (
        "get_fii_dii_flows",
        "[market] Latest FII and DII net institutional buy/sell flows. [read]",
        {"type": "object", "properties": {}, "required": []},
    ),
    (
        "get_market_status",
        "[market] Current NSE/BSE market open/closed status. [read]",
        {"type": "object", "properties": {}, "required": []},
    ),
    (
        "get_market_holidays",
        "[market] NSE/BSE market trading holidays calendar. [read]",
        {
            "type": "object",
            "properties": {"year": {"type": "integer"}},
            "required": [],
        },
    ),
    (
        "get_company_profile",
        "[market] Company fundamental profile (sector, industry, market cap). [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_financial_ratios",
        "[market] Key financial ratios (P/E, P/B, ROE, ROCE, Debt/Equity). [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_financials",
        "[market] Income statement, balance sheet, and cash flow statements. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_shareholding",
        "[market] Promoter, FII, DII, and retail shareholding pattern. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_corporate_actions",
        "[market] Dividends, splits, bonus issues, and AGM corporate actions. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    (
        "get_peers",
        "[market] Sector peer companies and valuation comparison. [read]",
        {
            "type": "object",
            "properties": {"symbol": {"type": "string"}},
            "required": ["symbol"],
        },
    ),
    # ── Phase 2b Wave M4: Calculators (compute-only) ──────────────────────────
    (
        "calculate_brokerage",
        "[market] Compute brokerage, STT, GST, and breakeven charges for a trade. [read]",
        {
            "type": "object",
            "properties": {
                "segment": {"type": "string"},
                "buyPrice": {"type": "number"},
                "sellPrice": {"type": "number"},
                "quantity": {"type": "integer"},
            },
            "required": ["buyPrice", "sellPrice", "quantity"],
        },
    ),
    (
        "calculate_margin",
        "[market] Compute required SPAN/exposure margin for an order. [read]",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "side": {"type": "string"},
                "quantity": {"type": "integer"},
                "price": {"type": "number"},
                "product": {"type": "string"},
            },
            "required": ["symbol", "quantity", "price"],
        },
    ),
]

_MUTATE_TOOLS = [
    # ── T1 Writes: Watchlist, Journal, Paper Buy/Sell ─────────────────────────
    (
        "create_watchlist",
        "[market][write][T1] Create a user watchlist. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
            },
            "required": ["name"],
        },
    ),
    (
        "add_watchlist_item",
        "[market][write][T1] Add a stock symbol to a watchlist. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "watchlistId": {"type": "string"},
                "symbol": {"type": "string"},
            },
            "required": ["watchlistId", "symbol"],
        },
    ),
    (
        "remove_watchlist_item",
        "[market][write][T1] Remove a stock symbol from a watchlist (no watchlist delete in v1). Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "watchlistId": {"type": "string"},
                "symbol": {"type": "string"},
            },
            "required": ["watchlistId", "symbol"],
        },
    ),
    (
        "create_journal_entry",
        "[journal][write][T1] Create a trading journal entry. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "title": {"type": "string"},
                "notes": {"type": "string"},
                "emotion": {"type": "string"},
            },
            "required": ["symbol", "title", "notes"],
        },
    ),
    (
        "update_journal_entry",
        "[journal][write][T1] Update an existing trading journal entry. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "entryId": {"type": "string"},
                "notes": {"type": "string"},
                "lessons": {"type": "string"},
            },
            "required": ["entryId"],
        },
    ),
    (
        "place_paper_order",
        "[paper][write][T1] Record a simulated BUY or SELL trade in the user's kind=PAPER portfolio. Do NOT ask the user for a portfolio id: omit portfolioId and the user's Paper portfolio is found automatically. Use the live quote as price. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "portfolioId": {"type": "string"},
                "symbol": {"type": "string"},
                "side": {"type": "string", "enum": ["BUY", "SELL"]},
                "quantity": {"type": "integer"},
                "price": {"type": "number"},
            },
            "required": ["symbol", "side", "quantity", "price"],
        },
    ),
    # ── T2 Writes: Portfolio Edit (NEVER delete_portfolio) & Basket Drafts ────
    (
        "rename_portfolio",
        "[portfolio][write][T2] Rename an existing portfolio (never deletes). Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "portfolioId": {"type": "string"},
                "newName": {"type": "string"},
            },
            "required": ["portfolioId", "newName"],
        },
    ),
    (
        "add_portfolio_holding",
        "[portfolio][write][T2] Add a holding to a portfolio. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "portfolioId": {"type": "string"},
                "assetClass": {"type": "string"},
                "symbol": {"type": "string"},
                "quantity": {"type": "number"},
                "avgPrice": {"type": "number"},
            },
            "required": ["portfolioId", "symbol", "quantity", "avgPrice"],
        },
    ),
    (
        "update_portfolio_holding",
        "[portfolio][write][T2] Update a holding in a portfolio. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "portfolioId": {"type": "string"},
                "assetClass": {"type": "string"},
                "symbol": {"type": "string"},
                "quantity": {"type": "number"},
                "avgPrice": {"type": "number"},
            },
            "required": ["portfolioId", "symbol", "quantity", "avgPrice"],
        },
    ),
    (
        "remove_portfolio_holding",
        "[portfolio][write][T2] Remove a single holding from a portfolio (never deletes the portfolio). Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "portfolioId": {"type": "string"},
                "assetClass": {"type": "string"},
                "symbol": {"type": "string"},
            },
            "required": ["portfolioId", "symbol"],
        },
    ),
    (
        "create_basket_draft",
        "[basket][write][T2] Create a basket draft from stocks and quantities, e.g. items=[{\"symbol\":\"TCS\",\"quantity\":2}]. "
        "Do NOT ask the user for an investment amount; omit it unless they gave one. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "amount": {"type": "number", "description": "Optional INR amount; omit if not stated."},
                "items": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["name", "items"],
        },
    ),
    (
        "update_basket_draft",
        "[basket][write][T2] Update a basket draft. Requires HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "draftId": {"type": "string"},
                "name": {"type": "string"},
                "amount": {"type": "number"},
                "items": {"type": "array"},
            },
            "required": ["draftId"],
        },
    ),
    # ── T3 Writes: Live OMS Orders & Create Portfolio from Basket ─────────────
    (
        "place_order",
        "[order][write][T3] Place a live buy or sell order. Requires T3 HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "symbol": {"type": "string"},
                "quantity": {"type": "integer"},
                "side": {"type": "string", "enum": ["BUY", "SELL"]},
                "orderType": {"type": "string"},
                "price": {"type": "number"},
            },
            "required": ["symbol", "quantity", "side"],
        },
    ),
    (
        "modify_order",
        "[order][write][T3] Modify an open OMS order. Requires T3 HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "orderId": {"type": "string"},
                "quantity": {"type": "integer"},
                "price": {"type": "number"},
            },
            "required": ["orderId"],
        },
    ),
    (
        "cancel_order",
        "[order][write][T3] Cancel an open OMS order. Requires T3 HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {"orderId": {"type": "string"}},
            "required": ["orderId"],
        },
    ),
    (
        "create_portfolio_from_basket",
        "[basket][write][T3] Create a new portfolio from an approved basket draft. Requires T3 HITL confirmation. [mutate]",
        {
            "type": "object",
            "properties": {
                "basketId": {"type": "string"},
                "portfolioName": {"type": "string"},
                "amount": {"type": "number"},
            },
            "required": ["basketId", "portfolioName", "amount"],
        },
    ),
    (
        "create_basket",
        "Create a new investment basket. [mutate]",
        {
            "type": "object",
            "properties": {"userId": {"type": "string"}, "name": {"type": "string"}},
            "required": ["userId", "name"],
        },
    ),
    (
        "add_basket_item",
        "Add a stock to a basket. [mutate]",
        {
            "type": "object",
            "properties": {
                "basketId": {"type": "string"},
                "symbol": {"type": "string"},
                "weight": {"type": "number"},
            },
            "required": ["basketId", "symbol", "weight"],
        },
    ),
    (
        "remove_basket_item",
        "Remove a stock from a basket. [mutate]",
        {
            "type": "object",
            "properties": {
                "basketId": {"type": "string"},
                "symbol": {"type": "string"},
            },
            "required": ["basketId", "symbol"],
        },
    ),
    (
        "rebalance_basket",
        "Rebalance basket weights to target allocation. [mutate]",
        {
            "type": "object",
            "properties": {"basketId": {"type": "string"}},
            "required": ["basketId"],
        },
    ),
]

# Local HTTP tools that must not reach the LLM when MCP is the call path.
LEGACY_DOMAIN_TOOLS = (
    frozenset(
        {
            "get_benchmark_comparison",
            "get_holding_details",
            "analyze_etf_overlap",
            "count_etfs",
            "get_fund_details",
            "web_search",
        }
    )
    | PHANTOM_AGENT_TOOLS
)

# Meta-tools for API testing (kept when ENABLE_API_TESTING).
_API_TESTING_TOOL_NAMES = frozenset(
    {
        "register_api_spec",
        "search_apis",
        "get_api_workflow",
        "generate_payload",
        "execute_api",
        "validate_response",
    }
)


def mcp_agent_tool_allowlist() -> frozenset[str]:
    """Agent-facing tool names that map to MCP (plus optional mutate tools)."""
    names = {name for name, _, _ in _READ_TOOLS}
    if settings.AI_WRITE_TOOLS_ENABLED:
        names |= {name for name, _, _ in _MUTATE_TOOLS}
    return frozenset(names)


def is_finance_contract_tool(
    name: str, prefixes: tuple[str, ...] = FINANCE_CONTRACT_PREFIXES
) -> bool:
    """True when a dig-auth contract tool name is finance-safe for Fin AI."""
    n = (name or "").strip()
    return bool(n) and any(n.startswith(p) for p in prefixes)


def filter_finance_contract_tools(
    tools: list[dict],
    *,
    prefixes: tuple[str, ...] = FINANCE_CONTRACT_PREFIXES,
    limit: int | None = None,
) -> list[dict]:
    """Keep only finance-relevant contract tools; drop QA/admin/identity noise."""
    kept: list[dict] = []
    for tool in tools:
        name = tool.get("name") or tool.get("function", {}).get("name") or ""
        if not is_finance_contract_tool(str(name), prefixes=prefixes):
            continue
        kept.append(tool)
        if limit is not None and len(kept) >= limit:
            break
    return kept


def register_finance_contract_tools(
    tools: list[dict],
    *,
    override: bool = False,
    limit: int | None = None,
) -> int:
    """
    Register allowlisted dig-auth contract tools into TOOL_REGISTRY.

    Call with the result of MCP tools/list (or a static pack snapshot). Off by
    default until FIN_CONTRACT_MCP_TOOLS_ENABLED=true and packs are mounted.
    """
    if not getattr(settings, "FIN_CONTRACT_MCP_TOOLS_ENABLED", False):
        return 0

    from shared.tools.registry import TOOL_REGISTRY, _TOOL_IMPL

    selected = filter_finance_contract_tools(tools, limit=limit)
    count = 0
    for tool in selected:
        name = str(
            tool.get("name") or tool.get("function", {}).get("name") or ""
        ).strip()
        if not name:
            continue
        desc = str(
            tool.get("description")
            or tool.get("function", {}).get("description")
            or f"[contract] {name}"
        )
        params = (
            tool.get("inputSchema")
            or tool.get("parameters")
            or tool.get("function", {}).get("parameters")
            or {"type": "object", "properties": {}}
        )
        exists = any(t.get("function", {}).get("name") == name for t in TOOL_REGISTRY)
        if exists and not override:
            continue
        if exists and override:
            TOOL_REGISTRY[:] = [
                t for t in TOOL_REGISTRY if t.get("function", {}).get("name") != name
            ]
            _TOOL_IMPL.pop(name, None)
        TOOL_REGISTRY.append(
            {
                "type": "function",
                "function": {"name": name, "description": desc, "parameters": params},
            }
        )
        _TOOL_IMPL[name] = _mcp_tool(name)
        count += 1
    if count:
        logger.info(
            "register_finance_contract_tools: added=%d registry=%d",
            count,
            len(TOOL_REGISTRY),
        )
    return count


def prune_legacy_domain_tools() -> int:
    """
    Drop legacy analysis_client HTTP tools from TOOL_REGISTRY when MCP is configured.

    register_mcp_tools(override=True) replaces overlapping names, but phantom / ETF /
    benchmark tools remain and inflate the LLM catalog (~18 tools).
    """
    if not (settings.MCP_BASE_URL or "").strip():
        return 0

    from shared.tools.registry import OPENAPI_EXECUTOR_MAP, TOOL_REGISTRY, _TOOL_IMPL

    allow = mcp_agent_tool_allowlist()
    kept: list[dict] = []
    removed = 0

    for tool in TOOL_REGISTRY:
        name = tool.get("function", {}).get("name")
        if not name:
            kept.append(tool)
            continue

        if name in allow:
            kept.append(tool)
            continue
        if settings.ENABLE_API_TESTING and name in _API_TESTING_TOOL_NAMES:
            kept.append(tool)
            continue
        if name in OPENAPI_EXECUTOR_MAP:
            kept.append(tool)
            continue
        if name in LEGACY_DOMAIN_TOOLS:
            _TOOL_IMPL.pop(name, None)
            removed += 1
            continue

        kept.append(tool)

    TOOL_REGISTRY[:] = kept
    if removed:
        logger.info(
            "prune_legacy_domain_tools: removed %d tools (registry=%d allow=%d mcp=%s)",
            removed,
            len(TOOL_REGISTRY),
            len(allow),
            settings.MCP_BASE_URL,
        )
    return removed


def register_mcp_tools(*, override: bool = False) -> int:
    from shared.tools.registry import TOOL_REGISTRY, _TOOL_IMPL

    count = 0
    all_tools = _READ_TOOLS + (_MUTATE_TOOLS if settings.AI_WRITE_TOOLS_ENABLED else [])

    def _remove_tool(tool_name: str) -> None:
        TOOL_REGISTRY[:] = [
            t for t in TOOL_REGISTRY if t.get("function", {}).get("name") != tool_name
        ]
        _TOOL_IMPL.pop(tool_name, None)

    for name, desc, params in all_tools:
        exists = any(t.get("function", {}).get("name") == name for t in TOOL_REGISTRY)
        if exists and not override:
            continue
        if exists and override:
            _remove_tool(name)
        TOOL_REGISTRY.append(
            {
                "type": "function",
                "function": {"name": name, "description": desc, "parameters": params},
            }
        )
        _TOOL_IMPL[name] = _mcp_tool(name)
        count += 1
    prune_legacy_domain_tools()
    logger.info(
        "register_mcp_tools: %d tools (override=%s write_enabled=%s mcp_base=%s registry=%d)",
        count,
        override,
        settings.AI_WRITE_TOOLS_ENABLED,
        settings.MCP_BASE_URL,
        len(TOOL_REGISTRY),
    )
    return count
