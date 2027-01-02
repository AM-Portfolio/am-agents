# Fin Agents 2.0 — Full Tool Inventory + Testing Plan

> **Companion to:** [`FIN_AGENTS_2_TOOL_PLAN.md`](./FIN_AGENTS_2_TOOL_PLAN.md)  
> **Purpose:** List **every** Fin AI tool we add, **where** it is wired, then **test** reads and writes separately so we know **working vs not working** before ship.  
> **Rule:** Do **not** test Cursor federation (~114). Only Fin domain tools below.

---

## 0. Where tools are added (source of truth)

| Layer | Path | What lives here |
|---|---|---|
| MCP Java `@Tool` catalog | `am-core-services/services/am-mcp-server/.../tools/*Tools.java` | Real backend tools (must exist before agent can call them) |
| Fin-agent allowlist | `am-agents/fin-portfolio-agent/shared/mcp_ext/tools.py` | `_READ_TOOLS` (always) + `_MUTATE_TOOLS` (only if `AI_WRITE_TOOLS_ENABLED=true`) |
| Catalog alignment set | same file → `MCP_CATALOG_READ_TOOLS` | Names expected on live MCP (tests) |
| User-id bind | same file → `_BIND_USERID_TOOLS` | JWT `sub` forced as `userId` |
| Feature flags | `shared/core/config.py` + Helm `values*.yaml` | `AI_WRITE_TOOLS_ENABLED` (default **false**) |
| HITL confirm (writes) | `am_fin_portfolio_analysis/api.py` → `/api/v1/ai/actions/confirm` | Propose → user confirm → execute |
| System prompt | `shared/prompts/system.py` | When to call which domain |
| Unit tests | `tests/test_mcp_*.py`, `test_finance_contract_allowlist.py`, `test_phase1_agent_center.py` | Registration / bind / flag gating |
| Live probe report | `~/.asrax/fin-mcp-tool-probe-report.json` | Pass/fail per MCP tool (JWT smoke) |
| This inventory | `docs/FIN_AGENTS_2_TOOL_TESTING_PLAN.md` | Checklist + scoreboard |

**Order of work (always):**

1. Tool exists on **MCP** (or stub marked `MCP_MISSING`).  
2. Tool listed in **`_READ_TOOLS` / `_MUTATE_TOOLS`**.  
3. **Unit tests** green.  
4. **Live probe** with real user JWT → update scoreboard.  
5. Only then treat as **WORKING** for Fin AI.

---

## 1. Master inventory — READ tools (target = 27)

Status legend:

| Status | Meaning |
|---|---|
| `WIRED` | In `_READ_TOOLS` today |
| `TO_ADD` | On MCP, not yet in agent allowlist |
| `MCP_OK` / `MCP_FLAKY` / `MCP_FAIL` / `UNTESTED` | Live probe result |
| `AGENT_OK` / `AGENT_FAIL` / `AGENT_UNTESTED` | Fin-agent turn / chat result |

### 1.1 Portfolio (6)

| # | Tool name | Where added | Agent status | MCP probe | Agent smoke | Notes |
|---:|---|---|---|---|---|---|
| 1 | `get_portfolio_summary` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Bind userid |
| 2 | `get_holdings` / agent `get_holdings_list` | MCP + `_READ_TOOLS` (alias) | WIRED | UNTESTED | AGENT_UNTESTED | Alias in `_MCP_NAME_ALIASES` |
| 3 | `get_holding_detail` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Needs `symbol` |
| 4 | `get_portfolio_overviews` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |
| 5 | `get_portfolio_by_id` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Needs `portfolioId` |
| 6 | `get_portfolio_advanced_analytics` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Needs `portfolioId` |

### 1.2 Market (6)

| # | Tool name | Where added | Agent status | MCP probe | Agent smoke | Notes |
|---:|---|---|---|---|---|---|
| 7 | `get_stock_quote` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Read-only market |
| 8 | `search_instruments` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |
| 9 | `get_historical_data` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |
| 10 | `get_market_movers` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Index movers ≠ user book |
| 11 | `get_sector_performance` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |
| 12 | `get_indices_data` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |

### 1.3 Trade read (7)

| # | Tool name | Where added | Agent status | MCP probe | Agent smoke | Notes |
|---:|---|---|---|---|---|---|
| 13 | `get_recent_activity` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |
| 14 | `get_trade_history` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Needs `symbol` |
| 15 | `get_unrealised_pnl` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |
| 16 | `filter_trades` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Prior probe flaky on SSE |
| 17 | `get_trades_by_date_range` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Needs dates |
| 18 | `get_trade_metrics` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Needs `portfolioId` |
| 19 | `get_trade_portfolio_summaries` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | Needs `portfolioId` |

### 1.4 Analysis (3)

| # | Tool name | Where added | Agent status | MCP probe | Agent smoke | Notes |
|---:|---|---|---|---|---|---|
| 20 | `get_top_movers` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | User book movers |
| 21 | `get_sector_allocation` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |
| 22 | `get_market_cap_allocation` | MCP + `_READ_TOOLS` | WIRED | UNTESTED | AGENT_UNTESTED | |

### 1.5 Basket read — Phase A (5) — **add first, then test**

| # | Tool name | Where added | Agent status | MCP probe | Agent smoke | Notes |
|---:|---|---|---|---|---|---|
| 23 | `get_basket_opportunities` | MCP (exists) → add `_READ_TOOLS` + `MCP_CATALOG_READ_TOOLS` | TO_ADD | UNTESTED | AGENT_UNTESTED | Phase A |
| 24 | `get_basket_exposure` | same | TO_ADD | UNTESTED | AGENT_UNTESTED | Phase A |
| 25 | `get_basket_allocations` | same | TO_ADD | UNTESTED | AGENT_UNTESTED | Phase A |
| 26 | `get_basket_preview` | same | TO_ADD | UNTESTED | AGENT_UNTESTED | Phase A |
| 27 | `calculate_basket_quantities` | same | TO_ADD | UNTESTED | AGENT_UNTESTED | Phase A |

### 1.6 Market expansion — Phase 2b (23 planned)

Tools are listed with their backend routes in [`FIN_AGENTS_2_TOOL_PLAN.md`](./FIN_AGENTS_2_TOOL_PLAN.md) §9.5a. All start as `TO_ADD` / `UNTESTED`.

| Wave | Tools | Count |
|---|---|---:|
| M1 | `get_index_performance`, `get_available_indices`, `get_technical_analysis`, `get_seasonality`, `get_market_heatmap`, `get_monthly_performance`, `get_ipo_list`, `get_ipo_detail`, `get_ipo_subscription`, `get_ipo_calendar` | 10 |
| M2 | `get_option_chain`, `get_oi_data`, `get_oi_change`, `get_futures_quote` (route gap) | 4 |
| M3 | `get_fii_dii_flows`, `get_market_status`, `get_market_holidays`, `get_company_profile`, `get_financial_ratios`, `get_financials`, `get_shareholding`, `get_corporate_actions`, `get_peers` | 9 |
| M4 | `calculate_brokerage`, `calculate_margin` (compute only) | 2 |

Writes added: `create_watchlist`, `add_watchlist_item`, `remove_watchlist_item` (T1). Paper buy and sell use `place_paper_order`.

### Read scoreboard (live probe 2026-11-07 — prod MCP via PF `:18080`, `user1`)

Report: `~/.asrax/fin-mcp-tool-probe-report.json` · script: `~/.asrax/bin/fin_mcp_tool_probe.py`

| Bucket | Target | Wired in agent | MCP working / empty_ok | MCP broken | Notes |
|---|---:|---:|---:|---:|---|
| Portfolio | 6 | 6 | 4 | 2 | `get_holding_detail`, `get_portfolio_by_id` Jackson errors |
| Market | 6 | 6 | 6 | 0 | `get_indices_data`/`get_historical_data` empty but callable |
| Trade read | 7 | 7 | 3 | 4 | 4 trade filters/metrics 500; history empty_ok |
| Analysis | 3 | 3 | 3 | 0 | |
| Basket read | 5 | 0 | 3 + 1 bad_args | 1 | opportunities timeout; quantities needs `investmentAmount` |
| **READ TOTAL** | **27** | **22** | **19** (+1 bad_args) | **7** | Agent still missing 5 basket wires |

**Out of scope for Fin AI reads:** `ask_finance_agent` (recursion), Cursor hub/ops tools, contract packs.

---

## 2. Master inventory — WRITE tools (target = 7)

Writes are **agent stubs** in `_MUTATE_TOOLS` today. They are **not** live MCP `@Tool`s yet.  
`AI_WRITE_TOOLS_ENABLED` must stay **false** until MCP + HITL pass.

### 2.1 Trade write — Phase B (3)

| # | Tool name | Where added | MCP `@Tool` | Agent stub | Flag | HITL | Probe | Notes |
|---:|---|---|---|---|---|---|---|---|
| 28 | `place_order` | MCP Java + `_MUTATE_TOOLS` | MISSING | PRESENT | off | required | UNTESTED | MVP |
| 29 | `modify_order` | same | MISSING | PRESENT | off | required | UNTESTED | MVP |
| 30 | `cancel_order` | same | MISSING | PRESENT | off | required | UNTESTED | MVP |

### 2.2 Basket write — Phase C (4)

| # | Tool name | Where added | MCP `@Tool` | Agent stub | Flag | HITL | Probe | Notes |
|---:|---|---|---|---|---|---|---|---|
| 31 | `create_basket` | MCP Java + `_MUTATE_TOOLS` | MISSING | PRESENT | off | required | UNTESTED | |
| 32 | `add_basket_item` | same | MISSING | PRESENT | off | required | UNTESTED | |
| 33 | `remove_basket_item` | same | MISSING | PRESENT | off | required | UNTESTED | |
| 34 | `rebalance_basket` | same | MISSING | PRESENT | off | required | UNTESTED | |

### Write scoreboard (live probe 2026-11-07)

| Bucket | Target | MCP implemented | Agent wired under flag | HITL tested | Live working | Blocked |
|---|---:|---:|---:|---:|---:|---:|
| Trade write | 3 | **0** | stubs only | 0 | **0** | not in MCP `tools/list` |
| Basket write | 4 | **0** | stubs only | 0 | **0** | not in MCP `tools/list` |
| **WRITE TOTAL** | **7** | **0** | 7 stubs | 0 | **0** | Phase B/C |

---

## 3. Testing plan — READ tools (do this first)

### Gate R0 — Catalog alignment (no network)

```bash
cd am-agents/fin-portfolio-agent
pytest tests/test_mcp_catalog_alignment.py \
       tests/test_mcp_tool_registration.py \
       tests/test_finance_contract_allowlist.py \
       tests/test_prune_legacy_tools.py \
       tests/test_phase1_agent_center.py -q
```

**Pass means:** every `_READ_TOOLS` name maps to `MCP_CATALOG_READ_TOOLS` (after alias); writes stay off; no phantom tools.

### Gate R1 — MCP live probe (tool works?)

1. Point at env MCP (dev / preprod / prod via PF).  
2. Auth with **real user JWT** (not only client-credentials `user1`).  
3. `tools/list` → confirm all 27 names present (22 today; +5 after Phase A).  
4. Call **each** read tool with minimal valid args.  
5. Write results to `~/.asrax/fin-mcp-tool-probe-report.json`.

**Classify each tool:**

| Result | Count as |
|---|---|
| JSON / text payload (even empty list) | **WORKING** |
| Auth / 401 / 403 | **FAIL auth** |
| Timeout / empty SSE / protocol error | **FAIL transport** |
| Intermittent empty then OK | **FLAKY** (re-run 3×) |

**Exit for R1:** scoreboard filled; failing tools have owner + ticket; flaky tools not marked WORKING.

### Gate R2 — Fin-agent unit / mocked turn

- Mock `mcp_client.call_tool`.  
- One prompt per domain → assert expected tool name + bound `userId` from JWT.  
- Cover: portfolio, market, trade, analysis, basket (after Phase A).

### Gate R3 — In-app smoke (real chat)

Log in as real user; ask one question per domain; confirm UI numbers match tool output and logs show `mcp_call_end` success.

**Suggested prompts**

| Domain | Prompt |
|---|---|
| Portfolio | “Summarize my portfolio value and P&L” |
| Market | “What is the LTP of RELIANCE?” |
| Trade | “Show my recent trades” |
| Analysis | “What is my sector allocation?” |
| Basket | “Show basket opportunities for my portfolio” |

### Read DoD

- [ ] 27 tools in `_READ_TOOLS`  
- [ ] R0 unit tests green  
- [ ] R1 probe: WORKING count recorded (target ≥ 26/27; document any FLAKY)  
- [ ] R3 one smoke per domain with user JWT  

---

## 4. Testing plan — WRITE tools (separate track)

**Never** run write probes against prod with real money until HITL + sandbox path signed off.

### Gate W0 — Flag + stub safety

```bash
pytest tests/test_phase1_agent_center.py -k write -q
# AI_WRITE_TOOLS_ENABLED=false → mutate tools NOT in allowlist
```

### Gate W1 — MCP `@Tool` exists

For each of 28–34:

1. Implemented in `am-mcp-server` Java.  
2. Appears in MCP `tools/list`.  
3. Enforces JWT `sub` ownership (ignore spoofed `userId`).  
4. Dry-run or paper/sandbox path preferred for CI.

### Gate W2 — HITL path (required before flag on)

Flow under test:

1. User asks to place/modify/cancel / basket mutate.  
2. Agent **proposes** only (no execute).  
3. UI confirm → `POST /api/v1/ai/actions/confirm` with scope e.g. `ai:trade:write`.  
4. Only then MCP write tool runs.  
5. Audit log: attempt / confirm / execute / failure.

**Pass:** order/basket change only after confirm; cancel mid-flow leaves no side effect.

### Gate W3 — Sandbox live write probe

| Tool | Test action | Env | Pass criteria |
|---|---|---|---|
| `place_order` | Tiny qty paper / sandbox | dev | Order id returned; owned by JWT user |
| `modify_order` | Change qty on that order | dev | Updated; still owned |
| `cancel_order` | Cancel same | dev | Cancelled; audit row |
| `create_basket` | Create named basket | dev | Basket id owned by user |
| `add_basket_item` | Add symbol+weight | dev | Item present |
| `remove_basket_item` | Remove symbol | dev | Item gone |
| `rebalance_basket` | Rebalance | dev | Weights updated |

Record into scoreboard: WORKING / FAIL / BLOCKED.

### Gate W4 — Enable flag per env

1. Dev flag `true` only after W1–W3 green.  
2. Preprod repeat.  
3. Prod last; Helm stays `false` until sign-off.

### Write DoD

- [ ] 7 MCP write `@Tool`s exist  
- [ ] HITL confirm green for trade MVP (3) then basket (4)  
- [ ] Sandbox probe scoreboard filled  
- [ ] `AI_WRITE_TOOLS_ENABLED` still false in prod until signed off  

---

## 5. How to report “how many are working”

After each probe run, paste a block like this at the top of the probe JSON or in a PR comment:

```text
Fin AI tool probe — <env> — <date> — JWT user <redacted>

READ:  wired=22/27  mcp_ok=__  mcp_fail=__  mcp_flaky=__  agent_ok=__
WRITE: mcp_impl=0/7  hitl_ok=0/7  live_ok=0/7  flag=false

Failing reads: <names>
Flaky reads:   <names>
Blocked writes: all (MCP @Tool missing)
```

Update the scoreboard tables in **§1** and **§2** of this file after every meaningful run.

---

## 6. Execution order (checklist)

1. [ ] Freeze inventory (this file) — **done when committed**.  
2. [ ] Run **Gate R0** unit tests.  
3. [ ] Run **Gate R1** MCP probe for current **22** reads → fill scoreboard.  
4. [ ] Phase A: add **5** basket reads to `_READ_TOOLS` + catalog + prompt + tests.  
5. [ ] Re-run R0 + R1 for **27** reads → update scoreboard.  
6. [ ] Gate R2/R3 agent + in-app smoke.  
7. [ ] Phase B: implement **3** trade write MCP tools + HITL → Gates W0–W3.  
8. [ ] Phase C: **4** basket writes → same write gates.  
9. [ ] Flip write flag env-by-env only when write scoreboard is green.

---

## 7. Explicit non-goals

| Do not add / do not test in Fin AI | Why |
|---|---|
| Cursor federation ~114 tools | Ops/hub noise; wrong product |
| Full dig-auth contract packs (~853) | Optional later, filtered only |
| `ask_finance_agent` | Recursion into same agent |
| Silent writes without HITL | Safety |

---

## 8. Link back

Feature / phase narrative: [`FIN_AGENTS_2_TOOL_PLAN.md`](./FIN_AGENTS_2_TOOL_PLAN.md).  
This file is the **checklist + scoreboard** for “where tools go” and “how many work.”
