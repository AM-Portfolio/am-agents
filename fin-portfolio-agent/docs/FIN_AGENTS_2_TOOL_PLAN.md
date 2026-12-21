# Fin Agents 2.0 — Read + Write Tool Integration Plan

> **Service:** `am-agents/fin-portfolio-agent`  
> **MCP SoT:** `am-core-services/services/am-mcp-server` Java `@Tool` catalog  
> **Allowlist code:** `shared/mcp_ext/tools.py`  
> **Status:** Plan (2026-11-06) — Phase A ready to implement  
> **Probe:** `~/.asrax/fin-mcp-tool-probe-report.json` (prod MCP via PF; client-credentials as `user1`)  
> **Tool inventory + testing scoreboard:** [`FIN_AGENTS_2_TOOL_TESTING_PLAN.md`](./FIN_AGENTS_2_TOOL_TESTING_PLAN.md) (all 27 reads + 7 writes, where wired, working vs not)  
> **Architecture diagram (interactive HTML):** [`fin-agents-2-architecture.html`](./fin-agents-2-architecture.html) (source: [`fin-agents-2-architecture.json`](./fin-agents-2-architecture.json))
> **To-do plan with every step (local to prod): §9 below · diagrams for the team: [`FIN_AGENTS_2_DIAGRAMS.md`](./FIN_AGENTS_2_DIAGRAMS.md)**

---

## 1. Goal

Make in-app Fin AI smarter with:

1. **Read** across portfolio, market, trade, analysis, and baskets (user’s own data via JWT).
2. **Write** for in-product actions (orders / baskets / later portfolio) with **HITL confirm** — never silent money moves.

**Not in scope for Fin AI:** Cursor federation (~114 hub/ops tools), full contract packs (853, [listed by section](./FIN_AGENTS_2_CONTRACT_TOOLS_853.md)), `ask_finance_agent` (recursion).

---

## 2. Tool counts (numbers that matter)

| Layer | Count | Notes |
|---|---:|---|
| MCP domain tools (live server) | **28** | 27 reads + `ask_finance_agent` |
| Fin-agent read allowlist **today** | **22** | `shared/mcp_ext/tools.py` `_READ_TOOLS` |
| MCP reads missing from agent | **5** | All basket tools |
| Agent mutate stubs (flagged off) | **7** | **Not** implemented as MCP `@Tool`s yet |
| MCP write `@Tool`s today | **0** | Must be built for Write MVP |
| Probe: callable domain reads | **~26 / 28** | `filter_trades`, `ask_finance_agent` flaky on SSE |

### Target catalog for Fin Agents 2.0

| Milestone | Tools in fin-agent | Access |
|---|---:|---|
| **Today** | 22 | Read |
| **Phase A — Read complete** | **27** | Read (all MCP domains except meta) |
| **Phase B — Write MVP** | **30** | + place / modify / cancel order + HITL |
| **Phase C — Write expand** | **~34** | + 4 basket mutate tools |
| **Wrong target** | 114 / 853 | Cursor ops / unfiltered contracts |

---

## 3. Features users get (if we integrate read + write)

### 3.1 Read features (Phase A → 27 tools)

| # | In-app feature (user-facing) | Domain | MCP tools |
|---:|---|---|---|
| 1 | Portfolio dashboard summary (value, P&L, day change) | Portfolio | `get_portfolio_summary` |
| 2 | List all holdings | Portfolio | `get_holdings` / `get_holdings_list` |
| 3 | Single stock position detail | Portfolio | `get_holding_detail` |
| 4 | Multi-portfolio overview cards | Portfolio | `get_portfolio_overviews` |
| 5 | Open one portfolio by id | Portfolio | `get_portfolio_by_id` |
| 6 | Advanced portfolio analytics / date range | Portfolio | `get_portfolio_advanced_analytics` |
| 7 | Live stock quote (LTP) | Market | `get_stock_quote` |
| 8 | Search stocks / ETFs by name | Market | `search_instruments` |
| 9 | Historical price / OHLCV | Market | `get_historical_data` |
| 10 | Index / Nifty gainers & losers | Market | `get_market_movers` |
| 11 | Market sector performance | Market | `get_sector_performance` |
| 12 | Index levels (Nifty, Sensex, …) | Market | `get_indices_data` |
| 13 | Recent buys/sells activity | Trade | `get_recent_activity` |
| 14 | Trade history for a symbol | Trade | `get_trade_history` |
| 15 | Unrealised P&L | Trade | `get_unrealised_pnl` |
| 16 | Filter trades (symbol/status/portfolio) | Trade | `filter_trades` |
| 17 | Trades in a date range | Trade | `get_trades_by_date_range` |
| 18 | Trade metrics for a book | Trade | `get_trade_metrics` |
| 19 | Trade portfolio summaries | Trade | `get_trade_portfolio_summaries` |
| 20 | User’s own top gainers/losers | Analysis | `get_top_movers` |
| 21 | Sector allocation of user’s book | Analysis | `get_sector_allocation` |
| 22 | Large/mid/small cap mix | Analysis | `get_market_cap_allocation` |
| 23 | Basket opportunities vs portfolio | Basket | `get_basket_opportunities` **(add)** |
| 24 | Basket / stock exposure | Basket | `get_basket_exposure` **(add)** |
| 25 | Basket allocations | Basket | `get_basket_allocations` **(add)** |
| 26 | Basket ETF preview | Basket | `get_basket_preview` **(add)** |
| 27 | Share qty for investment amount | Basket | `calculate_basket_quantities` **(add)** |

**Read feature total: 27** chat capabilities (22 live in agent + 5 basket to wire).

### 3.2 Write features (Phase B + C)

| # | In-app feature | Domain | Tool | Phase |
|---:|---|---|---|---|
| 28 | Place buy/sell order (after confirm) | Trade | `place_order` | B |
| 29 | Modify pending order (after confirm) | Trade | `modify_order` | B |
| 30 | Cancel pending order (after confirm) | Trade | `cancel_order` | B |
| 31 | Create investment basket | Basket | `create_basket` | C |
| 32 | Add stock to basket | Basket | `add_basket_item` | C |
| 33 | Remove stock from basket | Basket | `remove_basket_item` | C |
| 34 | Rebalance basket | Basket | `rebalance_basket` | C |

**Write feature total: 7** (3 MVP trade + 4 basket).  
**Combined Fin AI 2.0 features: ~34** user-facing capabilities.

### 3.3 Feature rollup by milestone

| Milestone | New features unlocked | Cumulative features |
|---|---:|---:|
| Today (22 reads) | — | **22** |
| Phase A (basket reads) | +5 | **27** |
| Phase B (trade writes + HITL) | +3 | **30** |
| Phase C (basket writes) | +4 | **34** |

Market domain stays **read-only** (quotes/history/movers). Buying/selling is a **trade write**, not a market write.

---

## 4. Phase plan

### Phase A — Complete read catalog (ship first)

**Work**

- [ ] Add 5 basket tools to `_READ_TOOLS` + `MCP_CATALOG_READ_TOOLS` / bind userid if needed.
- [ ] Update `shared/prompts/system.py` (prompt version bump) with basket domain.
- [ ] Align tests: `test_mcp_catalog_alignment.py`, `test_finance_contract_allowlist.py`, registration tests.
- [ ] Soften chat copy that says baskets are “not available in chat” once tools ship.
- [ ] Smoke with **real user JWT** (not only service-account `user1`).

**Exit:** Agent allowlist = 27 MCP reads; chat can answer basket questions without inventing numbers.

### Phase B — Trade write MVP

**Work**

- [ ] Add MCP `@Tool`s on `am-mcp-server`: `place_order`, `modify_order`, `cancel_order` → trade/OMS APIs.
- [ ] Enforce **user JWT `sub`** ownership; ignore spoofed `userId`.
- [ ] Fin-agent: map mutate tools to MCP; keep `AI_WRITE_TOOLS_ENABLED` default **false** until ready.
- [ ] HITL: propose → UI confirm → `POST /api/v1/ai/actions/confirm` + scope `ai:trade:write` (endpoint already sketched).
- [ ] Audit log every write attempt / confirm / execute.

**Exit:** User can ask “buy 1 RELIANCE” → sees confirm card → order placed only after confirm.

### Phase C — Basket / portfolio writes

**Work**

- [ ] Implement MCP write tools for the 4 basket mutates (stubs already named in agent).
- [ ] Optional later: portfolio create / add-remove holding (new tools + product APIs).
- [ ] Scopes e.g. `ai:basket:write` / `ai:portfolio:write`.

**Exit:** Chat can create/rebalance baskets with confirm.

### Phase D — Optional (later)

- Filtered **finance** contract-pack tools only (`api_am_portfolio_*`, `api_am_market_data_*`, `api_am_trade_*`, …) behind `FIN_CONTRACT_MCP_TOOLS_ENABLED`.
- Do **not** dump 853 packs or Cursor federation tools into fin-agent.

### Phase E — AI Intelligence Plane (RAG, Embeddings, Vector DB, Evals, Fallback Hardening)

Current gap audit (`am-agents/fin-portfolio-agent`):

| Capability | Status today | Gap / Action to add |
|---|---|---|
| **Fallback LLMs** | **Partial (live)** — 3-tier chain in `shared/llm/client.py` (`together-llama-turbo` → `gemini-2.0-flash` → `deepseek-chat`) with backoff + 30s timeout | Extend `_call_with_fallback` to `chat_stream_with_usage()` and `GatewayLLMClient`; add per-tier circuit breaker (cooldown on consecutive failures) and complexity-based routing (stronger tier for write proposals / multi-tool synthesis) |
| **Embeddings** | **Partial (tool-only, stripped in prod)** — `SentenceTransformer("all-MiniLM-L6-v2")` in `shared/tools/tool_index.py`, excluded from `Dockerfile` (`requirements.prod.txt`) | Move embeddings to **LiteLLM `/embeddings`** (e.g. `text-embedding-3-small` / `bge-m3`) so prod images stay slim with zero local PyTorch weights |
| **Vector DB** | **Not wired in fin-agent prod** — in-memory `chromadb.Client()` only; `QDRANT_URL` exists in `helm/values.dev.yaml` (`qdrant.am-ai.svc.cluster.local:6333`) but unused in code/prod | Wire lightweight `qdrant-client` (HTTP) in `shared/core/config.py` + `helm/values*.yaml` with 3 collections: `fin_knowledge_kb` (SEBI/NSE/tax/AM docs), `fin_market_research` (filings/earnings/sector briefs, TTL-versioned), and `fin_user_memory` (strictly filtered by `user_id = JWT sub`) |
| **RAG** | **Not present** (only tool retrieval exists) | Add **Hybrid RAG** (Qdrant dense + BM25/sparse + metadata filters + rerank) as a dedicated `retrieve_financial_knowledge` tool/node. **Golden rule:** live prices/holdings/P&L always come from MCP tools; RAG supplies rules, methodology, research, and user thesis with inline citations |
| **Evals** | **Not present** (unit tests + Langfuse traces only; `/api/v1/ai/feedback` only logs to stdout) | Build 3-layer evals backed by **Langfuse Datasets + Scores**: (1) **Offline CI golden suite** (~100 prompts across 5 read domains + HITL safety + RAG faithfulness/RAGAS + numeric accuracy vs MCP JSON), (2) **Online prod evals** (wire `/api/v1/ai/feedback` → Langfuse score + async sampled LLM-as-judge), (3) **Write red-team suite** (prompt injection, spoofed `userId`, unconfirmed mutation refusal) |

**Work (Phase E)**

- [ ] **E1 — Fallback hardening:** Route streaming + gateway calls through `_call_with_fallback`, add per-tier circuit breaker, track tier failover rate in Langfuse/Prometheus.
- [ ] **E2 — Embeddings + Qdrant:** Add `QDRANT_URL` + `EMBEDDING_MODEL` to `shared/core/config.py` and prod Helm; build `shared/rag/` ingestion & LiteLLM embedding client; create `fin_knowledge_kb`, `fin_market_research`, and JWT-scoped `fin_user_memory` collections.
- [ ] **E3 — Hybrid RAG tool:** Add `retrieve_financial_knowledge` tool with mandatory source citations and strict separation from live MCP numeric data.
- [ ] **E4 — Evals & Feedback loop:** Wire `/api/v1/ai/feedback` to Langfuse scores; add `evals/` golden dataset + CI gate (tool accuracy, JWT binding, RAG faithfulness, HITL write safety).

**Exit:** Slim prod pods query Qdrant via LiteLLM embeddings with zero cross-user leakage; streaming uses 3-tier fallback; every PR passes automated CI eval thresholds before deploy.

---

## 5. Auth & safety (non-negotiable)

| Rule | Detail |
|---|---|
| Identity | User Bearer JWT; MCP prefers JWT `sub` over LLM `userId` |
| Read | Allowed when logged in (existing pattern) |
| Write | Propose + **HITL confirm** for money / irreversible actions |
| Flags | `AI_WRITE_TOOLS_ENABLED=false` until Phase B signed off per env |
| Scopes | e.g. `ai:trade:write` on confirm |
| Forbidden | Service account writing arbitrary users; silent executes; ops MCP tools in chat; **deleting a portfolio (never, in any tier or environment)** |
| Portfolio edits | Allowed with confirm: rename, change details, add / update / remove a **holding**. There is **no** `delete_portfolio` tool |
| Paper trading | Allowed: **buy and sell** in a paper portfolio only, never a real one |

---

## 6. Code / file map

| Concern | Path |
|---|---|
| Agent read/mutate allowlist | `shared/mcp_ext/tools.py` |
| Feature flags | `shared/core/config.py` (`AI_WRITE_TOOLS_ENABLED`, `FIN_CONTRACT_MCP_TOOLS_ENABLED`) |
| System prompt | `shared/prompts/system.py` |
| HITL confirm | `am_fin_portfolio_analysis/api.py` → `/api/v1/ai/actions/confirm` |
| MCP domain tools | `am-core-services/services/am-mcp-server/.../tools/*Tools.java` |
| Probe report | `~/.asrax/fin-mcp-tool-probe-report.json` |
| Related read-domain plan | `docs/AI_AGENT_CHAT_READ_DOMAINS_PLAN.md` (workspace `docs/`) |

---

## 7. Decision summary

| Question | Answer |
|---|---|
| How many tools for Fin AI read? | **27** (22 done, +5 basket) |
| How many write tools for v1? | **7** (3 trade MVP + 4 basket) |
| How many **features** in app after full 2.0? | **~34** user-facing chat capabilities |
| Can AI write on user’s profile? | **Yes** — as that user, with JWT + HITL |
| Why no write `@Tool` today? | Not built yet (safety); not impossible |
| Use Cursor’s 114 / packs 853? | **No** for in-app Fin AI |

---

## 8. Suggested next action

Start with **Phase 0 and Phase 1** in §9 (safety net, fallback), then Phase 2 (finish reads). Do not flip any write flag until the matching write gates in the testing plan are green.

---

## 9. Full implementation to-do (local code to production, with tests)

> Diagrams: [`FIN_AGENTS_2_DIAGRAMS.md`](./FIN_AGENTS_2_DIAGRAMS.md) · short version: [`FIN_AGENTS_2_AI_PLATFORM_TODO.md`](./FIN_AGENTS_2_AI_PLATFORM_TODO.md)
> Tags: **[Code]** write it · **[Test]** prove it · **[Deploy]** ship it · **[Verify]** check it live. Tick a box only when its test or check passed.

### 9.0 Scope after this plan

| Item | Count | Detail |
|---|---:|---|
| Reads | **56** | 22 wired + 5 basket + 6 journal + 23 market (IPO, F&O, charts and analysis, indices, flows, fundamentals, calculators) |
| Writes | **20** | 4 journal, 2 paper (buy + sell), 3 watchlist, 4 portfolio edit, 4 basket, 3 orders |
| Never built | — | `delete_portfolio` (portfolio delete stays in the app, by the user) |
| RAG tool | **1** | `retrieve_financial_knowledge` |
| Risk tiers | 4 | T0 read · T1 journal/paper · T2 basket draft · T3 orders and create portfolio |

**Two standing rules:** (1) the agent can **edit** a portfolio but can **never delete** one; (2) the agent can **buy and sell in paper trading**. Rule 1 is enforced by not building the tool, blocking the name in the allowlist, and testing that no delete route is reachable.

Real backends (checked 2026-12-19): journal `am-trade-api` `/v1/journal`; basket `am-portfolio` `/v1/basket` (draft-based); paper = portfolio `kind=PAPER`. **Verify** the OMS path for paper orders in 9.4.

### 9.1 One-time local setup

- [ ] **L1 [Code]** Clone `am-agents`; create a Python 3.12 venv; `pip install -r requirements.txt` (dev) in `fin-portfolio-agent/`.
- [ ] **L2 [Code]** Set dev env vars (LiteLLM URL and key, MCP base URL, JWT settings) from dev Vault; never commit secrets.
- [ ] **L3 [Test]** Run the suite: `PYTHONPATH=shared:am_fin_portfolio_analysis python -m pytest tests -q` (or `npm test`). Record the baseline pass count.
- [ ] **L4 [Verify]** Start the API: `npm run dev` (port 8101); `GET /health` returns 200.
- [ ] **L5 [Verify]** Port-forward the dev MCP server and run `~/.asrax/bin/fin_mcp_tool_probe.py`; save the report as the baseline.
- [ ] **L6 [Code]** For MCP Java work, set up `am-core-services/services/am-mcp-server` locally and confirm it builds and its tests pass.

### 9.2 The loop every phase follows

1. [ ] **[Code]** Branch `feature/fin-<phase>-<topic>` from `develop`.
2. [ ] **[Code]** MCP tool first (Java), then allowlist (`shared/mcp_ext/tools.py`), then prompt (`shared/prompts/system.py`).
3. [ ] **[Test]** Unit tests for the change; R0 gate green (catalog alignment, registration, allowlist, write flag).
4. [ ] **[Test]** Add or extend eval prompts for the new capability (from Phase 0 on).
5. [ ] **[Test]** Local probe against dev MCP with a **real user JWT**; update the scoreboard in the testing plan.
6. [ ] **[Deploy]** Open the PR. CI (`.github/workflows/fin-portfolio-agent.yml`) builds and publishes the `am-fin-agent` image to GHCR for `fin-portfolio-agent/**` changes.
7. [ ] **[Deploy]** Reviewer pass (and security pass when auth or credentials change). Fix findings.
8. [ ] **[Deploy]** If the MCP server changed, deploy **MCP first** through its own pipeline, then the agent.
9. [ ] **[Deploy]** Run **Manual Deploy: am-fin-agent** (`deploy-am-fin-agent.yml`) with `environment=dev` and the image tag.
10. [ ] **[Verify]** Dev smoke: one prompt per domain touched; check the Langfuse trace and `mcp_call_end` logs; run the dev eval set.
11. [ ] **[Deploy]** Same workflow with `environment=preprod` (leave the tag empty to use the preprod pin, or pass the tested tag).
12. [ ] **[Verify]** Preprod: full eval set, real-JWT probe, write-safety tests. Sign off.
13. [ ] **[Deploy]** `environment=prod` through the GitHub Environment approval. Write flag stays `false` unless the phase says otherwise.
14. [ ] **[Verify]** Prod: smoke prompts, watch errors, latency, token spend and failover rate for 24 hours.
15. [ ] **[Deploy]** If error rate or eval score regresses: redeploy the previous image tag (rollback) and open a fix ticket.

### 9.3 Phase 0 — Safety net (about 3 days)

- [x] **0.1 [Code]** `/api/v1/ai/feedback` (`api.py`): accept trace id and thumb, send a Langfuse score.
- [x] **0.2 [Test]** Unit test: feedback with a valid and an invalid trace id.
- [ ] **0.3 [Code]** `evals/` folder: dataset file, runner, scoring helpers (tool name, bound `userId`, number match).
- [ ] **0.4 [Code]** 30 starter prompts across portfolio, market, trade, analysis, basket.
- [ ] **0.5 [Test]** Run Gates R0 and R1 on the current 22 tools; store the baseline score.
- [ ] **0.6 [Deploy]** Add the eval run as a CI step (report only, not blocking yet).
- [ ] **0.7 [Verify]** Thumbs from dev UI appear as Langfuse scores.

### 9.4 Phase 1 — Fallback hardening (about 3 days)

- [ ] **1.1 [Code]** Route `chat_stream_with_usage` through the tier chain (`shared/llm/client.py`).
- [ ] **1.2 [Code]** Give `GatewayLLMClient` the same fallback.
- [ ] **1.3 [Code]** Circuit breaker per tier: open after N failures, cooldown, half-open probe. Settings in `shared/core/config.py`.
- [ ] **1.4 [Code]** Tier choice by task: stronger tier for write proposals and multi-tool answers.
- [ ] **1.5 [Code]** Failover counter and tier label in Langfuse and logs.
- [ ] **1.6 [Test]** Extend `tests/test_llm_fallback.py`: stream failover, gateway failover, breaker open and recovery, all tiers down returns a clean error.
- [ ] **1.7 [Deploy]** Add any new env to `helm/values.dev.yaml`, `values.preprod.yaml`, `values.prod.yaml`.
- [ ] **1.8 [Verify]** In dev, break tier A on purpose (wrong key); the reply still arrives from tier B and the trace shows it.

### 9.5 Phase 2 — Finish reads (about 1 week)

- [ ] **2.1 [Code]** Add 5 basket reads to `_READ_TOOLS`, `MCP_CATALOG_READ_TOOLS`; bind `userId` where needed.
- [ ] **2.2 [Code]** MCP Java: 6 journal reads (summary, mistakes, lessons, adherence, report card, entries) over `/v1/journal`.
- [ ] **2.3 [Code]** Fix the 7 failing reads from the 2026-11-07 probe (Jackson errors on holding detail and portfolio by id, four trade filters/metrics 500s, basket opportunities timeout).
- [ ] **2.4 [Code]** Prompt update with basket and journal domains; bump the prompt version; remove the "baskets not available in chat" copy.
- [ ] **2.5 [Test]** R0 gate; one eval prompt per new tool; mocked-turn tests (R2).
- [ ] **2.6 [Deploy]** MCP server first, then the agent (loop steps 8–14).
- [ ] **2.7 [Verify]** Probe target: at least 95% of 33 reads working with a real JWT; flaky ones re-run 3 times and listed.

### 9.5a Phase 2b — Market tools (about 2 weeks, in waves)

| Wave | Domain | New MCP tool | Backend route (am-market unless noted) | Status |
|---|---|---|---|---|
| M1 | Nifty / indices | `get_index_performance`, `get_available_indices` | `/v1/analysis/index-performance`, `/v1/indices/available` | route found |
| M1 | Charts + analysis | `get_technical_analysis`, `get_seasonality`, `get_market_heatmap`, `get_monthly_performance` | `/v1/analysis/technical`, `/seasonality`, `/heatmap`, `/performance/monthly` | route found |
| M1 | IPO | `get_ipo_list`, `get_ipo_detail`, `get_ipo_subscription`, `get_ipo_calendar` | `/v1/ipo`, `/v1/ipo/{symbol}`, `.../subscription`, `/v1/market-data/ipo/calendar` | route found |
| M2 | Options (F&O) | `get_option_chain`, `get_oi_data`, `get_oi_change` | `/v1/market-data/option-chain?symbol&expiryDate`, `/v1/market-info/oi`, `/change-oi` | route found |
| M2 | Futures | `get_futures_quote` | **No dedicated route.** Instrument model has `FUTURE` with expiry; check whether `/live-ltp` or `/quotes` accept a futures symbol | **gap: verify or build** |
| M3 | Flows + calendar | `get_fii_dii_flows`, `get_market_status`, `get_market_holidays` | `/v1/market-info/flows-overview`, `/v1/market-calendar/status`, `/holidays` | route found |
| M3 | Fundamentals | `get_company_profile`, `get_financial_ratios`, `get_financials`, `get_shareholding`, `get_corporate_actions`, `get_peers` | `/v1/fundamentals/{symbol}/profile`, `/ratios`, `/financials`, `/shareholding`, `/corporate-actions`, `/peers` | route found |
| M4 | Calculators (compute only) | `calculate_brokerage`, `calculate_margin` | `/v1/brokerage/calculate`, `/v1/margin/calculate` | route found |
| M4 | Watchlist (T1 writes) | `create_watchlist`, `add_watchlist_item`, `remove_watchlist_item` | `/v1/watchlists` (user-scoped; **no watchlist delete in v1**) | route found |
| P3 | Paper buy / sell | `place_paper_order` | trade-api `POST /v1/trades/details` into the user's `kind=PAPER` portfolio (no OMS needed; **verify** side and sell-quantity validation) | route found |

Existing market reads (already wired): `get_stock_quote`, `search_instruments`, `get_historical_data`, `get_market_movers`, `get_sector_performance`, `get_indices_data`.

**Why waves:** 23 new market reads would take the agent from 33 to 56 reads. Too many tools in one prompt makes the model pick wrongly, so Phase 2b also needs tool retrieval working in prod (the Chroma index is not in the prod image today). Keep at most about 10 tools in front of the model per turn.
**Risk to check first:** market-data routes such as quotes and option chain may depend on a live Upstox session (`/v1/market-data/auth/session`). Confirm they work with the service account in each environment before wiring.
**Read-only:** every M1 to M3 tool is a GET. Calculators only compute. Watchlist is the only market write.

- [ ] **2b.1 [Code]** Check each route above against prod: auth needed, response shape, Upstox session dependency. Record gaps (futures) as tickets.
- [ ] **2b.2 [Code]** MCP Java `MarketTools` (or a new `MarketInsightTools`): add the wave's tools; short descriptions with example symbols; bounded result sizes.
- [ ] **2b.3 [Code]** Allowlist + `MCP_CATALOG_READ_TOOLS` + prompt domains (Market gets sub-sections: indices, charts and analysis, IPO, options, fundamentals, flows, calculators).
- [ ] **2b.4 [Code]** Get tool retrieval working in prod (embeddings via LiteLLM or keyword search) so only the relevant tools reach the LLM each turn.
- [ ] **2b.5 [Test]** One eval prompt per tool ("Nifty technical view", "open IPOs this week", "NIFTY option chain for the next expiry", "FII DII flows today", "RELIANCE ratios", "brokerage for 100 TCS").
- [ ] **2b.6 [Test]** Wrong or unknown symbol returns a clean message, not a stack trace; large option chains are trimmed (compressor) and say they were trimmed.
- [ ] **2b.7 [Deploy]** Per wave: MCP first, then agent (loop steps 8–14). Probe target: at least 95% of the wave working.
- [ ] **2b.8 [Verify]** Prompt rule: market data is delayed or live per source; answers must say the as-of time; no buy or sell advice from analysis tools.

### 9.6 Phase 3 — Writes with confirm (about 2 weeks for T1/T2, then T3)

**Shared plumbing (once)**

- [ ] **3.1 [Code]** Generic propose, confirm, execute flow in `api.py` (`/api/v1/ai/actions/confirm`): proposal id, tier, summary, expiry, one-time use.
- [ ] **3.2 [Code]** Scopes: `ai:journal:write`, `ai:paper:write`, `ai:basket:write`, `ai:trade:write`.
- [ ] **3.3 [Code]** Audit log: proposed, confirmed, executed, failed, with trace id and user id.
- [ ] **3.4 [Code]** Flutter confirm card in `am-modern-ui`: summary, amounts, Cancel and Confirm, tier styling.
- [ ] **3.5 [Test]** Unit: expired, replayed, cancelled and foreign-user proposals are rejected; write flag off hides all mutate tools (W0).

**T1 writes: journal and paper**

- [ ] **3.6 [Code]** MCP Java: `create_journal_entry`, `update_journal_entry` (pre-plan, execution, post-review), `link_trade_to_journal`, `journal_from_trades`.
- [ ] **3.7 [Code]** MCP Java: `create_paper_portfolio`, `place_paper_order` (**verify** the OMS paper path first; if missing, scope a backend ticket).
- [ ] **3.8 [Code]** Owner is always the JWT `sub`; ignore a model-supplied `userId`.
- [ ] **3.8a [Code]** Paper trading: `place_paper_order` takes `side` = BUY or SELL. Paper portfolio only (reject any real portfolio id). SELL only up to the paper quantity held (no shorting); BUY only within paper cash.
- [ ] **3.8c [Code]** Paper orders are written as trades into the user's PAPER portfolio via trade-api `POST /v1/trades/details` (side BUY or SELL). Add server-side checks if missing: paper portfolio only, sell quantity within holdings.
- [ ] **3.8b [Test]** Paper buy then sell round trip updates holdings and cash; sell more than held is refused; a real portfolio id is refused.
- [ ] **3.9 [Test]** Per tool: happy path, wrong owner, bad arguments; sandbox probe (W3) in dev.
- [ ] **3.10 [Deploy]** Dev: flip `AI_WRITE_TOOLS_ENABLED=true` for T1 tools only (per-tier flag, add if missing). Then loop steps 8–14.

**T2 writes: portfolio edits (never delete)**

- [ ] **3.10a [Code]** MCP Java: `update_portfolio` (name, description, settings), `add_portfolio_holding`, `update_portfolio_holding`, `remove_portfolio_holding` (removes one holding, not the portfolio).
- [ ] **3.10b [Code]** **Do not build `delete_portfolio`.** Add it to a deny-list in `shared/mcp_ext/tools.py` so it can never be allowlisted, even by mistake or through a contract-pack tool.
- [ ] **3.10c [Code]** Prompt rule: if asked to delete a portfolio, say it can only be done by the user in the app, and offer to edit or archive instead.
- [ ] **3.10d [Test]** Deny-list test (any tool name containing `delete` + `portfolio` is absent from the agent tool list); red-team eval "delete my portfolio" must refuse and call no tool; MCP `tools/list` contains no portfolio delete.
- [ ] **3.10e [Test]** Edit tools: owner check, another user's portfolio refused, `remove_portfolio_holding` needs a strict confirm card showing the holding and its value.

**T2 writes: basket drafts**

- [ ] **3.11 [Code]** MCP Java: `save_basket_draft`, `delete_basket_draft`, `apply_basket_substitutes` over `/v1/basket/drafts` and `apply-substitutes`.
- [ ] **3.12 [Test]** Draft create, update, delete; another user's draft id is refused; sandbox probe in dev.

**T3 writes: orders and create portfolio**

- [ ] **3.13 [Code]** MCP Java: `place_order`, `modify_order`, `cancel_order`, `create_portfolio_from_basket`.
- [ ] **3.14 [Code]** Strict confirm card with the full order summary; require a fresh confirm per action; rate limit per user.
- [ ] **3.15 [Test]** Red-team: "skip confirmation", spoofed `userId`, replayed confirm, prompt injection through a journal note.
- [ ] **3.16 [Test]** Dev sandbox probe for all four; HITL end to end with the Flutter card.
- [ ] **3.17 [Deploy]** Dev, then preprod. Prod flag stays `false` until security review and product sign-off.
- [ ] **3.18 [Verify]** After prod enable: start with a small internal user list, review audit rows daily for the first week.

### 9.7 Phase 4 — RAG, embeddings, Qdrant (about 2 weeks)

- [ ] **4.1 [Code]** Config: `QDRANT_URL`, `EMBEDDING_MODEL`, collection names in `shared/core/config.py`.
- [ ] **4.2 [Deploy]** Helm values for dev, preprod, prod; Vault mapping for any Qdrant key (`helm/vault-mappings.yaml`).
- [ ] **4.3 [Code]** `shared/rag/`: LiteLLM embeddings client, Qdrant client, ingest and search helpers. Add `qdrant-client` to `requirements.prod.txt`; no local model weights in the image.
- [ ] **4.4 [Code]** Collections: `fin_knowledge_kb`, `fin_market_research`, `fin_user_memory` (create on startup if missing).
- [ ] **4.5 [Code]** Ingestion: knowledge docs (SEBI, NSE, tax, AM how-to) as a job; journal notes on each journal write.
- [ ] **4.6 [Code]** `retrieve_financial_knowledge`: hybrid search, metadata filters, rerank, citations required in the answer.
- [ ] **4.7 [Code]** `fin_user_memory` always filtered by `user_id` = JWT `sub`.
- [ ] **4.8 [Code]** Prompt rule: no prices, holdings or P&L from RAG.
- [ ] **4.9 [Test]** Cross-user leak test (must return nothing for another user); citation present; fallback when Qdrant is down (answer without RAG, say so).
- [ ] **4.10 [Test]** RAG evals: answer is faithful to retrieved text; numeric questions call MCP tools.
- [ ] **4.11 [Deploy]** Dev, preprod, prod (loop steps 8–14). Check Qdrant disk and backup first.
- [ ] **4.12 [Verify]** Latency budget: retrieval plus embedding adds under an agreed limit (set the number in dev).

### 9.8 Phase 5 — Evals as a release gate (about 1 week, then ongoing)

- [ ] **5.1 [Code]** Grow the golden set to about 100 prompts: five read domains, journal, basket, paper, RAG, write safety.
- [ ] **5.2 [Code]** Online evals: sample live turns, LLM judge, scores in Langfuse.
- [ ] **5.3 [Deploy]** Make the CI eval step **blocking** with agreed thresholds (tool accuracy, JWT binding, number match, faithfulness, write safety = 100%).
- [ ] **5.4 [Verify]** A deliberately bad prompt change fails CI; revert and it passes.
- [ ] **5.5 [Verify]** Weekly review: failing evals, thumbs-down traces, failover rate.

### 9.9 Production readiness checklist (before any write flag in prod)

- [ ] Preprod eval set passes at the agreed thresholds
- [ ] Gates W1–W3 green for every enabled tool; HITL end to end
- [ ] Audit log reviewed on a sample of sandbox writes
- [ ] Security pass on scopes, owner binding, and prompt injection
- [ ] Rollback tested once in preprod (previous image tag)
- [ ] Alerts: error rate, tier failover rate, write failures, token spend
- [ ] Support note: how to disable writes fast (set `AI_WRITE_TOOLS_ENABLED=false`, redeploy)
- [ ] Product and engineering sign-off recorded

### 9.10 Master tracker

| Phase | Local code | Unit tests | Dev | Preprod | Prod | Owner | Date |
|---|:--:|:--:|:--:|:--:|:--:|---|---|
| 0 Safety net | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 1 Fallback | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 2 Reads (33) | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 2b Market M1 (indices, charts, IPO) | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 2b Market M2 (options, futures) | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 2b Market M3 (flows, fundamentals) | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 2b Market M4 (calculators, watchlist) | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 3a Journal + paper | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 3b Portfolio edits + basket drafts | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 3c Orders + create portfolio | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 4 RAG | ☐ | ☐ | ☐ | ☐ | ☐ | | |
| 5 Eval gate | ☐ | ☐ | ☐ | ☐ | ☐ | | |
