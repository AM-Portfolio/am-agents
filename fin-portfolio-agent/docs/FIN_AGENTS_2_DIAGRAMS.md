# Fin Agents 2.0 — Diagrams for the Team

> Use this page to introduce the to-do plan. Each diagram has an interactive HTML version (open in a browser, supports light/dark, zoom, guided views, "Present" mode) and a quick copy below that renders on GitHub.
> Plan text: [`FIN_AGENTS_2_AI_PLATFORM_TODO.md`](./FIN_AGENTS_2_AI_PLATFORM_TODO.md) · full steps: [`FIN_AGENTS_2_TOOL_PLAN.md`](./FIN_AGENTS_2_TOOL_PLAN.md) §9 · scoreboard: [`FIN_AGENTS_2_TOOL_TESTING_PLAN.md`](./FIN_AGENTS_2_TOOL_TESTING_PLAN.md)

| # | Diagram | Question it answers | Interactive file |
|---:|---|---|---|
| 1 | Target AI platform | What does the finished system look like? | [`fin-agents-2-ai-platform.architecture.html`](./fin-agents-2-ai-platform.architecture.html) |
| 2 | Roadmap | In what order do we build it? | [`diagrams/roadmap.html`](./diagrams/roadmap.html) |
| 3 | Local to production | How does a change reach prod safely? | [`diagrams/delivery-pipeline.html`](./diagrams/delivery-pipeline.html) |
| 4 | Write with confirm | How does the agent write for a user safely? | [`diagrams/write-confirm.html`](./diagrams/write-confirm.html) |
| 5 | Existing tool architecture | What is wired today? | [`fin-agents-2-architecture.html`](./fin-agents-2-architecture.html) |

Sources are the `.json` files next to each `.html`. Regenerate with the archify skill (`node bin/archify.mjs deliver <type> <spec.json> <out.html> --quality showcase`).

---

## 1. Target AI platform

```mermaid
flowchart LR
  App[AM Investment app] -->|chat + JWT| API[Fin Agent API]
  KC[Keycloak] -.verify.-> API
  API --> Core[Agent core]
  Core -->|retrieve| RAG[(Qdrant RAG - NEW)]
  RAG -.embed.-> Emb[Embeddings via LiteLLM - NEW]
  Core -->|tool calls| MCP[MCP server]
  MCP -->|REST + JWT sub| Svc[AM services: trade / journal / basket]
  Core -->|chat| LLM[LLM fallback A, B, C]
  LLM -.scores.-> Evals[(Evals - NEW)]
  App -.user confirms.-> Gate[Confirm gate]
  Gate -->|confirmed write| MCP
```

Say: live numbers come from MCP tools; RAG adds rules and research with sources; writes only run after the user confirms.

## 2. Roadmap

```mermaid
flowchart LR
  P0[P0 Safety net] --> P1[P1 Fallback] --> P2[P2 Finish reads] --> P3a[P3 Journal + paper writes] --> P3b[P3 Basket + orders] --> Prod[Prod rollout]
  P2 -.-> P4[P4 RAG + Qdrant] -.-> P5[P5 Eval gate]
  P5 -->|must pass| Prod
```

Say: build the safety net first, reads before writes, low-risk writes before real orders, and nothing reaches prod until evals pass.

## 3. Local to production

```mermaid
flowchart LR
  Code[Code on feature branch] --> Tests[Unit tests + evals] --> PR[PR + image build] --> Dev[Dev: probe + smoke] --> Pre[Preprod: real JWT + evals] --> Gate{Approval} --> Prod[Prod: flag off, then on]
  Prod -.error spike.-> RB[Roll back to previous tag]
```

## 4. Write with confirm

```mermaid
sequenceDiagram
  actor U as User
  participant A as Fin API
  participant C as Agent core
  participant G as Confirm gate
  participant M as MCP server
  participant S as AM service
  U->>A: make a journal entry
  A->>C: turn + JWT
  C->>G: propose (no execute)
  G-->>U: confirm card
  U->>G: tap confirm
  G->>M: write tool call
  M->>S: REST, owner = JWT sub
  S-->>M: created
  M-->>U: result + audit row
```

---

## Talking order for a team intro (10 minutes)

1. Diagram 1: the target, in one minute.
2. Diagram 2: the order and why.
3. Diagram 4: why no write is ever silent.
4. Diagram 3: how every step is tested on the way to prod.
5. Ask for owners per phase using the checklist in `FIN_AGENTS_2_TOOL_PLAN.md` §9.
