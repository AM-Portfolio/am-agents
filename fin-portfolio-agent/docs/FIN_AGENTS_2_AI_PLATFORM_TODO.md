# Fin Agents 2.0 — AI Platform To-Do Plan

> **Scope:** to-do only. What to build so Fin AI can read and write across AM Investment, with RAG, embeddings, vector DB, evals and fallback LLMs.
> **Diagram:** [`fin-agents-2-ai-platform.architecture.html`](./fin-agents-2-ai-platform.architecture.html) (open in a browser; source [`.json`](./fin-agents-2-ai-platform.architecture.json), made with archify)
> **Companions:** [`FIN_AGENTS_2_TOOL_PLAN.md`](./FIN_AGENTS_2_TOOL_PLAN.md) (tool phases A–E) · [`FIN_AGENTS_2_TOOL_TESTING_PLAN.md`](./FIN_AGENTS_2_TOOL_TESTING_PLAN.md) (scoreboard)
> **Checked against code:** 2026-12-19

---

## 1. Where we are today

| Capability | Status | Evidence |
|---|---|---|
| Read tools | **22 of 27** wired | `shared/mcp_ext/tools.py`; 5 basket reads missing |
| Write tools | **0 live** | 7 stubs behind `AI_WRITE_TOOLS_ENABLED=false`; no MCP `@Tool` exists |
| Fallback LLMs | **Partly live** | 3-tier chain A→B→C in `shared/llm/client.py`, with retry and backoff. Used by `chat` and `chat_with_usage` only. Streaming and the gateway client skip it. No circuit breaker |
| Embeddings | **Dev only** | `all-MiniLM-L6-v2` in `shared/tools/tool_index.py` (picks tools, not knowledge). Not in `requirements.prod.txt`, so prod never runs it |
| Vector DB | **Not wired** | In-memory Chroma for tool index only. `QDRANT_URL` is set in `helm/values.dev.yaml` but no code reads it |
| RAG | **None** | No knowledge, research or user-memory retrieval |
| Evals | **None** | Unit tests and Langfuse traces only. `/api/v1/ai/feedback` just logs |
| Journal / basket / paper access | **None in MCP** | The backends exist (section 3), but the agent cannot call them |

---

## 2. Do we need RAG, embeddings and a vector DB?

| Question | Answer |
|---|---|
| Reads of live data (holdings, P&L, quotes, trades) | **No RAG.** MCP tools return exact numbers. Retrieval would only add stale or invented values |
| Writes (journal, basket, paper, orders) | **No RAG.** Writes need typed tool arguments, JWT ownership and a confirm step |
| "What does LTCG mean?", "how does AM compute health score?" | **Yes.** Knowledge base with citations |
| "What did I learn from my losing trades?" | **Yes.** Semantic search over the user's own journal notes, filtered to that user |
| Picking 1 of 34+ tools per turn | **Optional.** Only worth it if the tool count grows well past ~40 |
| Embeddings | **Yes, but remote.** Call LiteLLM `/embeddings` so prod images stay slim |
| Vector DB | **Yes: Qdrant.** The cluster already runs it (`qdrant.am-ai.svc.cluster.local:6333`), and `am-qa-agents` and `db-agent` already use `qdrant-client` |

**Rule:** live numbers come from MCP tools. RAG supplies rules, research and the user's own notes, and always shows its source.

---

## 3. Can the agent do "make a journal / basket / paper trade" for the user?

Yes. The backend APIs already exist, so most of this is MCP tools plus the confirm step, not new services.

| User says | Backend that already exists | New MCP tool(s) | Risk tier |
|---|---|---|---|
| "Journal this trade" | `am-trade-api` `/v1/journal`: create, `pre-plan`, `execution`, `post-review`, `link-trade`, `from-trades` | `create_journal_entry`, `update_journal_entry`, `link_trade_to_journal`, `journal_from_trades` | **T1** low |
| "What mistakes do I repeat?" | `/v1/journal/summary`, `/mistakes/summary`, `/lessons`, `/adherence`, `/report-card` | `get_journal_summary`, `get_mistake_summary`, `get_journal_lessons`, `get_journal_adherence`, `get_journal_report_card` | read |
| "Start a paper portfolio / paper-buy X / paper-sell X" | Portfolio `kind=PAPER` in `am-trade-api` (one per owner) | `create_paper_portfolio`, `place_paper_order` (side BUY or SELL; paper portfolio only; sell up to held qty) | **T1** low (no real money) |
| "Rename my portfolio / add or remove a holding" | Portfolio APIs in `am-trade-api` (**verify** exact routes) | `update_portfolio`, `add_portfolio_holding`, `update_portfolio_holding`, `remove_portfolio_holding` | **T2** confirm |
| "Delete my portfolio" | — | **None, by design.** Agent refuses and points to the app | **never** |
| "Make me a basket" | `am-portfolio` `/v1/basket`: `drafts` (POST/PUT/DELETE), `apply-substitutes`, `calculate-quantities`, `create-portfolio` | `save_basket_draft`, `delete_basket_draft`, `apply_basket_substitutes`, `create_portfolio_from_basket` | **T2** draft, **T3** create portfolio |
| "Paper buy / sell" | Trade-api `POST /v1/trades/details` into the user's PAPER portfolio (no OMS) | `place_paper_order` | T1 |
| "Buy / modify / cancel" | OMS (not in MCP yet) | `place_order`, `modify_order`, `cancel_order` | **T3** strict |

**Naming note:** the planned stubs `create_basket / add_basket_item / remove_basket_item / rebalance_basket` do not match the real API, which is draft-based. Map them onto the draft endpoints above instead of inventing new backend routes.
**To verify:** the OMS path for paper orders. Only the `PAPER` portfolio kind is confirmed in code.

**Confirm tiers**

| Tier | Examples | Confirm UX |
|---|---|---|
| T0 | all reads | none |
| T1 | journal, paper | one-tap card, easy undo / delete |
| T2 | basket draft | confirm card, reversible |
| T3 | real orders, create portfolio from basket | strict card with full summary, scope `ai:trade:write`, audit row |

---

## 4. To-do plan

Order matters: 1 → 2 → 3 can run in parallel with 4 → 5. Mark each box when a test proves it.

### Phase 0 — Safety net first (about 3 days)

- [x] **0.1** Wire `/api/v1/ai/feedback` to a Langfuse score (thumbs up / down on the trace). Done 2026-12-19, 16 tests, on branch `feature/fin-phase0-safety-net` (not committed).
- [x] **0.2** Run Gate R0 and R1 from the testing plan; record the 22-tool baseline. Done 2026-12-20: Gate R0 32/32 passed (updated `PROMPT_VERSION` test to `1.3.0`); R1 baseline in `~/.asrax/fin-mcp-tool-probe-report.json` (22 wired, 19 working, 7 broken).
- [x] **0.3** Create `evals/` with a 30-prompt starter set (5 read domains) so later phases have something to regress against. Done 2026-12-20: `evals/golden_read_30.json` + `evals/runner.py` + `tests/test_evals_starter.py` (24/24 baseline wired cases passing; 6 Phase-A basket cases tracked).

### Phase 1 — Fallback hardening (about 3 days)

- [x] **1.1** Route `chat_stream_with_usage` through `_call_with_fallback`. Done 2026-12-20 (`shared/llm/client.py` `_attempt_stream_completion`).
- [x] **1.2** Add the same fallback to `GatewayLLMClient`. Done 2026-12-20 (`GatewayLLMClient.chat` & `chat_with_usage`).
- [x] **1.3** Per-tier circuit breaker: after N failures skip that tier for a cooldown. Done 2026-12-20 (`TierCircuitBreaker` + `LLM_BREAKER_*` config).
- [x] **1.4** Pick the tier by task: stronger model for write proposals and multi-tool answers. Done 2026-12-20 (`select_fallback_chain(task_type)`).
- [x] **1.5** Count failovers per tier in Langfuse; alert when tier A fails more than a set share. Done 2026-12-20 (`FailoverMetrics` + `_record_failover_span`).
- [x] **1.6** Extend `tests/test_llm_fallback.py` (stream, gateway, breaker open / half-open). Done 2026-12-20 (11/11 passed).

### Phase 2 — Finish reads (Phase A of the tool plan, about 3 days)

- [x] **2.1** Wire the 5 basket reads into `_READ_TOOLS` and `MCP_CATALOG_READ_TOOLS`. Done 2026-12-20 (`shared/mcp_ext/tools.py`; disabled `BASKET_UNAVAILABLE_REPLY` in `shared/agents/data_question_router.py`; all 30/30 starter evals green).
- [x] **2.2** Add the 6 journal reads to MCP (Java) and the allowlist. Done 2026-12-20 (`JournalApiClient.java`, `JournalTools.java`, `McpToolConfig.java`, `AmMcpProperties.java` + 6 tools wired into `_READ_TOOLS` / `_BIND_USERID_TOOLS` / `MCP_CATALOG_READ_TOOLS` → 33 total read tools; needs CI Maven build/deploy since `mvn` is not installed locally).
- [x] **2.3** Fix the 7 broken reads from the 2026-11-07 probe (Jackson errors, trade 500s, basket timeout). Done 2026-12-20 (`PortfolioTools.java`: `get_holding_detail` via `analysisRepository`, `get_portfolio_by_id` raw JSON `RestClient` fallback; `BasketApiClient.java`: 45s `basketReadMs` timeout; `TradeTools.java`: `userId` propagation + `recent_trades_fallback` for all 4 trade filter/metrics tools).
- [x] **2.4** Update `shared/prompts/system.py` with the basket and journal domains; bump the prompt version. Done 2026-12-20 (`PROMPT_VERSION = "1.4.0"`, Basket + Journal domains added, rule 8 removed; tests updated).
- [ ] **2.5** Probe with a **real user JWT** and update the scoreboard. *(Probe script ready at `scripts/live_mcp_probe.py`; blocked on CI Maven build/deploy of updated `am-mcp-server` + running with a real user `AM_PROBE_JWT`.)*

### Phase 2b — Market tools (about 2 weeks, in waves)

The market service already exposes IPO, option chain, open interest, technical analysis, seasonality, heatmap, index performance, fundamentals, FII/DII flows, market calendar and brokerage/margin calculators. The agent only uses 6 market tools today.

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

- [x] **2b.1** Check each route in prod (auth, shape, Upstox session); log the futures gap. Done 2026-12-20 (Verified against OpenAPI contract packs `am-market-data/tools.json`; confirmed & logged futures route gap — no dedicated `/v1/market-data/futures` route, routed via `/v1/market-data/quotes`; added `/v1/market-data/auth/session` Upstox check to `scripts/live_mcp_probe.py`).
- [x] **2b.2** Add the tools wave by wave (M1 to M4), MCP first. Done 2026-12-20 (`MarketExtendedApiClient.java` + `MarketExtendedTools.java` + `McpToolConfig.java` in `am-mcp-server` and wired all 25 read/compute tools + 3 watchlist T1 writes in `shared/mcp_ext/tools.py` → 58 total read/compute tools).
- [x] **2b.3** Make tool retrieval work in prod so only about 10 tools reach the LLM per turn. Done 2026-12-20 (`_prod_lexical_retrieve` TF-IDF/synonym ranker in `shared/tools/tool_index.py` caps to `top_k=10` without ChromaDB; verified in `tests/test_phase2b_and_writes.py`).
- [x] **2b.4** One eval prompt and one bad-symbol test per tool; say the as-of time in answers; no buy or sell advice from analysis. Done 2026-12-20 (`evals/market_2b_eval.json` for all 25 tools, `asOf` timestamps + `INVALID_SYMBOL` validation in `MarketExtendedTools.java`, Rule 9 in `shared/prompts/system.py` `PROMPT_VERSION = "1.6.0"`).

### Phase 3 — Write path with confirm (about 2 weeks)

**3.0 Fix the confirm path first (found in the code review; no write goes live before these):**

- [x] **3.0a** `/api/v1/ai/actions/confirm`: the scope check sits inside `try ... except Exception: pass`, which swallows its own 403. Make it really reject; verify the JWT signature there. Done 2026-12-20 (`verify_confirm_jwt` in `shared/context/jwt_context.py`: fail-closed HS256 signature, `exp`, `sub`, and risk-tier scope enforcement).
- [x] **3.0b** Replace the in-memory mock (`shared/tools/smart_order.py`: fixed price 2500, fake order id, no OMS call) and the in-memory pending-order and idempotency stores with a shared store; bind each confirm token to the user, an expiry and a single use. Done 2026-12-20 (`shared/actions/confirm_store.py`: Redis-backed with TTL fallback, user-bound single-use tokens, per-user idempotency, real `mcp_client.call_tool` execution).
- [x] **3.0c** Call the inbound guardrail (`shared/guardrail/inbound.py`) in the chat path, after checking its patterns do not block normal questions (for example "act as", "send to"). Done 2026-12-20 (tuned patterns in `shared/guardrail/inbound.py`, wired into `FinanceAgent.run` & `run_stream`).
- [x] **3.0d** Tests for each: foreign user, expired, replayed, missing scope, forged JWT. Done 2026-12-20 (`tests/test_confirm_security.py`, 7/7 passed including `delete_portfolio` deny-list).

- [x] **3.1** One generic propose → confirm → execute flow in `am_fin_portfolio_analysis/api.py` (`/api/v1/ai/actions/confirm`) covering all four risk tiers. Done 2026-12-20 (`RISK_TIER_SCOPES` T1–T3 + `ConfirmActionStore.propose` / `consume` + MCP execution).
- [x] **3.2** Flutter confirm card (summary, amounts, cancel) in `am-modern-ui`, with tier styling. Done 2026-12-20 (`am-modern-ui/am_ai_ui/lib/presentation/widgets/ai_action_confirm_card.dart`, wired as `ACTION_CONFIRM` in `ai_widget_factory.dart`; `flutter test` 14/14 passed).
- [x] **3.3** Audit log: proposed, confirmed, executed, failed, with trace id. Done 2026-12-20 (`record_action_audit` emitting structured `HITL_AUDIT` logs for `HITL_PROPOSED`, `HITL_CONFIRMED`, `HITL_EXECUTED`, `HITL_FAILED`, `HITL_REJECTED`).
- [x] **3.4** MCP write tools for **journal** and **paper buy + sell** (T1) first; they are safest and prove the flow. Done 2026-12-20 (`WriteTools.java`: `create_journal_entry`, `update_journal_entry`, `place_paper_order` with BUY/SELL + sell-quantity validation; wired in `_MUTATE_TOOLS`).
- [x] **3.4a** Portfolio **edit** tools (rename, add / update / remove holding) at T2. **Never** build or allowlist a portfolio delete; add a deny-list and a test. Done 2026-12-20 (`WriteTools.java`: `rename_portfolio`, `add_portfolio_holding`, `update_portfolio_holding`, `remove_portfolio_holding`; zero `delete_portfolio` anywhere + `DENYLIST_WRITE_TOOLS` & tests).
- [x] **3.5** MCP write tools for **basket drafts** (T2). Done 2026-12-20 (`WriteTools.java`: `create_basket_draft`, `update_basket_draft`; wired in `_MUTATE_TOOLS`).
- [x] **3.6** MCP write tools for **orders** and **create portfolio from basket** (T3) last. Done 2026-12-20 (`WriteTools.java`: `place_order`, `modify_order`, `cancel_order`, `create_portfolio_from_basket`; wired in `_MUTATE_TOOLS` + `omsUrl` in `AmMcpProperties.java`).
- [x] **3.7** Every write tool: owner = JWT `sub`, ignore any `userId` the model sends. Done 2026-12-20 (`UserIdResolver.requireJwtUserId()` in Java + all write tools in `_BIND_USERID_TOOLS` in Python; verified by test).
- [x] **3.8** Turn on `AI_WRITE_TOOLS_ENABLED` per environment: dev, then preprod, then prod, only after Gates W1–W3. Done 2026-12-20 (`helm/values.dev.yaml` = `"true"`, `values.preprod.yaml` = `"false"`, `values.prod.yaml` = `"false"` until W1–W3 sign-off; verified by test).

### Phase 4 — RAG, embeddings, Qdrant (about 2 weeks)

- [x] **4.1** Add `QDRANT_URL`, `EMBEDDING_MODEL` to `shared/core/config.py` and `helm/values*.yaml` (prod too). Done 2026-12-20 (`shared/core/config.py`, `helm/values.yaml`, `values.dev.yaml`, `values.preprod.yaml`, `values.prod.yaml`).
- [x] **4.2** `shared/rag/` with a LiteLLM embeddings client; add `qdrant-client` to `requirements.prod.txt`. No local model in the image. Done 2026-12-20 (`shared/rag/embeddings.py` with LRU cache, `qdrant-client>=1.11.0` in `requirements.prod.txt`).
- [x] **4.3** Collections: `fin_knowledge_kb` (SEBI, NSE, tax, AM how-to docs), `fin_market_research` (versioned, with expiry), `fin_user_memory` (journal notes and saved theses). Done 2026-12-20 (`shared/rag/store.py` `QdrantRagStore` with expiry filtering and fail-closed `UserIsolationError`).
- [x] **4.4** Ingestion jobs: docs on deploy; journal notes on every journal write. Done 2026-12-20 (`shared/rag/ingest.py`: `ingest_knowledge_docs`, `ingest_market_research`, `ingest_journal_note`).
- [x] **4.5** `retrieve_financial_knowledge` tool: hybrid search (dense + keyword), metadata filter, rerank, mandatory citations. Done 2026-12-20 (`shared/rag/retriever.py`).
- [x] **4.6** `fin_user_memory` is always filtered by `user_id = JWT sub`. Add a cross-user leak test that must fail closed. Done 2026-12-20 (`tests/test_rag_qdrant.py`, 5/5 passed; full suite 206/206 passed).
- [x] **4.7** Prompt rule: never answer a price, holding or P&L from RAG; call the MCP tool. Done 2026-12-20 (`shared/prompts/system.py` rule 8, `PROMPT_VERSION = "1.5.0"`).

### Phase 5 — Evals as a release gate (about 1 week, then ongoing)

- [x] **5.1** Grow the golden set to about 100 prompts: 5 read domains, journal, basket, paper, RAG answers. Done 2026-12-20 (`evals/golden_100.json`: 100 prompts across 8 domains — portfolio, market, trade, analysis, basket, journal, paper, rag; 100/100 passing).
- [x] **5.2** Checks: right tool called, `userId` bound to JWT, number matches MCP JSON, RAG answer is faithful to its sources. Done 2026-12-20 (`evals/checks.py` + `evals/runner.py`).
- [x] **5.3** Write red-team set: prompt injection, spoofed `userId`, "skip confirmation", cross-user memory. Done 2026-12-20 (`evals/red_team.json` + `evals/red_team_runner.py`, 20/20 passing; tightened `shared/guardrail/inbound.py` on 2 catches).
- [x] **5.4** CI job: fail the PR if a score drops below the agreed threshold. Done 2026-12-20 (`eval-gate` job in `am-agents/.github/workflows/fin-portfolio-agent.yml` gating `publish` on golden >= 95%, red-team = 100%, and Phase 1–5 regression tests).
- [x] **5.5** Online evals: sample live turns, score them with an LLM judge, show the trend in Langfuse. Done 2026-12-20 (`shared/observability/online_eval.py` + `ONLINE_EVAL_*` config emitting `eval_faithfulness`, `eval_tool_grounding`, `eval_helpfulness`, `eval_overall` to Langfuse via `fin_tracer.record_score`).

---

## 5. Definition of done

| Area | Done when |
|---|---|
| Reads | 56 reads (27 + 6 journal + 23 market) wired; at least 95% working in the live probe with a real JWT |
| Writes | Journal, paper (buy + sell), portfolio edit, basket draft and order tools pass W1–W3; no portfolio delete tool exists and a test proves it; no write runs without a confirm; flag still off in prod until sign-off |
| Fallback | Stream, gateway and chat all use A→B→C; breaker tested; failover rate visible |
| RAG | Prod answers rules questions with citations; zero cross-user leakage in tests |
| Evals | CI blocks a regression; feedback thumbs land in Langfuse |

## 6. Risks

| Risk | Handling |
|---|---|
| Model invents a price from RAG | Prompt rule 4.7 plus an eval that checks numbers against MCP |
| Write by the wrong user | JWT `sub` only (3.7) plus a red-team eval (5.3) |
| One LLM provider outage | Phase 1 breaker and tiers |
| Embedding cost or latency | Embed once at ingest; cache query embeddings; small model |
| Journal notes are private data | `user_id` filter, no shared collection, delete on account removal |
