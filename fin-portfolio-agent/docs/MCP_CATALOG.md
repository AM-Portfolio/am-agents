# MCP product catalog (fin-portfolio-agent)

Fin-agent chat loads a **product-filtered** tool catalog from `am-mcp-server`, indexes it for retrieval, and only passes **core ∪ top‑k** tools to the LLM (max ~20). Cursor’s `asrax` hybrid face is unrelated.

## Env

| Variable | Default | Meaning |
|----------|---------|---------|
| `MCP_BASE_URL` | cluster / `https://am.asrax.in/mcp` | Java MCP base (no `/sse`) |
| `MCP_CATALOG_PATH` | `data/mcp-catalog.json` | Disk cache |
| `MCP_CATALOG_TTL_SECONDS` | `21600` (6h) | Cache freshness |
| `MCP_CATALOG_REFRESH` | unset | `1` = force re-fetch |
| `MCP_CATALOG_SYNC_TIMEOUT_SECONDS` | `20` | SSE list_tools timeout |
| `MCP_RETRIEVE_MODE` | `hybrid` | `hybrid` or `keyword` |
| `MCP_RETRIEVE_TOP_K` | `12` | Retrieved long-tail count |
| `MCP_LLM_TOOLS_MAX` | `20` | Cap for LLM `tools=` |
| `AI_WRITE_TOOLS_ENABLED` | `false` | Include mutate tools in catalog / workflow mutate steps |
| `MCP_CATALOG_LIVE` | unset | `1` = run live integration tests |

## Boot

`boot_mcp_catalog()` on API startup: register core → sync/filter → register catalog executors → `index_all_tools()`. On failure: **core_only** or **degraded** (stale cache). Liveness is not blocked.

## Dig (Kind am-dev-apps)

amctl `--env dev` where dev is the nonprod key used for dig Kind. Dig kubeconfig: `~/.asrax/kubeconfig.am-dev-apps.yaml` (context `kind-am-dev-apps`), namespace `am-agents-dev`.

From fin-portfolio-agent — load `GHCR_TOKEN` from `~/.asrax/credentials.env` first, then:

- `am deploy doctor --env dev`
- `am deploy --env dev --via gitops --tag pilot-<unix>`

Nested image: `ghcr.io/am-portfolio/am-agents/am-fin-agent`. Dig MCP URL is in `values.dev.yaml` (`am-mcp-server-dev.am-agents-dev`).

If Contabo pin fails (`gh` 401), the image may still be on GHCR — roll dig via kubectl / local `am gitops set-tag`, then Contabo sync when `gh` works. MCP catalog SSE often returns **401** on dig until MCP auth is wired; agent stays **core_only** but playbooks/workflows still run.

## Chat routing precedence

On each user turn (`agent_node`):

1. **Static reply** — greetings / canned phrases (no tools).
2. **Playbook** — parallel fan-out for fixed read intents (`shared/agents/playbooks.py`).
3. **Workflow** — sequential steps + field maps (`shared/agents/workflows.py`); mutate steps run only when `AI_WRITE_TOOLS_ENABLED=true` and the tool is registered.
4. **Forced matcher** — single forced tool call for clear data questions.
5. **Retrieve + LLM** — `core ∪ top‑k` tools + system prompt.

| Layer | Execution | Examples |
|-------|-----------|----------|
| Playbook | `asyncio.gather` (parallel) | portfolio overview, market pulse, allocation view |
| Workflow | Sequential; optional `when=writes_enabled` | suggest basket from gainers, paper trade preview |

### Workflows vs multi-year gainers

`suggest_basket_from_gainers` uses **today’s** `get_market_movers` (no 3y historical step in v1). When product exposes a multi-year gainers/catalog tool, swap or prepend that step in `workflows.py`.

### Write gate

Default `AI_WRITE_TOOLS_ENABLED=false`: catalog omits mutate tools; workflow steps with `when=writes_enabled` are **skipped** and the synthesized answer tells the user to use the app (or enable writes).

## Description quality

Noisy OpenAPI descriptions on am-mcp-server hurt retrieval. Improve tool descriptions server-side as a follow-up; chat embeds `[service]` tags to help.
