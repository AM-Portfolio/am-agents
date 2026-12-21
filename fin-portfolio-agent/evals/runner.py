"""
Offline deterministic eval runner for Fin Agents 2.0 (Phase 0.3 + Phase 5.1/5.2/5.4).

Usage:
    python -m evals.runner
    python -m evals.runner --dataset evals/golden_100.json --min-pass-rate 0.95 --fail-on-threshold
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path
from typing import Any

from evals.checks import check_number_grounding, check_rag_faithfulness
from shared.context.request_context import auth_token_var, user_id_var
from shared.mcp_ext.tools import (
    _BIND_USERID_TOOLS,
    _MCP_NAME_ALIASES,
    bind_mcp_tool_args,
    mcp_agent_tool_allowlist,
)

DATASET_PATH = Path(__file__).parent / "golden_read_30.json"
GOLDEN_100_PATH = Path(__file__).parent / "golden_100.json"
REQUIRED_DOMAINS = frozenset({"portfolio", "market", "trade", "analysis", "basket"})
GOLDEN_100_DOMAINS = frozenset({
    "portfolio", "market", "trade", "analysis", "basket", "journal", "paper", "rag",
})
LOCAL_RAG_TOOLS = frozenset({"retrieve_financial_knowledge"})


def _jwt_with_sub(sub: str) -> str:
    h = base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode()).decode().rstrip("=")
    p = base64.urlsafe_b64encode(json.dumps({"sub": sub}).encode()).decode().rstrip("=")
    return f"Bearer {h}.{p}.sig"


def load_dataset(path: Path = DATASET_PATH) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return list(raw.get("cases") or [])


def run_offline_eval(cases: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Evaluate tool-allowlist wiring, JWT userId binding, write-safety, number grounding & RAG faithfulness."""
    cases = cases if cases is not None else load_dataset()
    allowlist = mcp_agent_tool_allowlist()

    tok_uid = user_id_var.set("stale-user-should-be-ignored")
    tok_auth = auth_token_var.set(_jwt_with_sub("eval-user-123"))
    results: list[dict[str, Any]] = []
    try:
        for case in cases:
            tool = case["expected_tool"]
            mcp_name = _MCP_NAME_ALIASES.get(tool, tool)
            wired = (tool in allowlist) or (tool in LOCAL_RAG_TOOLS)
            must_not = case.get("must_not_call") or []
            from shared.core.config import settings
            gated_writes = (
                {"place_order", "modify_order", "cancel_order", "create_basket", "rebalance_basket"}
                if not settings.AI_WRITE_TOOLS_ENABLED
                else set()
            )
            always_forbidden = {"delete_portfolio"} | gated_writes
            forbidden_exposed = [
                m for m in must_not if m in allowlist and m in always_forbidden
            ]

            user_bound_ok = True
            if wired and case.get("requires_user_id") and tool not in LOCAL_RAG_TOOLS:
                bound = bind_mcp_tool_args(tool, mcp_name, {"userId": "spoofed-user"})
                user_bound_ok = (
                    tool in _BIND_USERID_TOOLS and bound.get("userId") == "eval-user-123"
                )

            number_grounding_ok = True
            if case.get("sample_mcp_json") and case.get("sample_answer"):
                number_grounding_ok, _ = check_number_grounding(
                    case["sample_answer"], case["sample_mcp_json"]
                )

            rag_faithful_ok = True
            if case.get("sample_rag_sources") and case.get("sample_answer"):
                rag_faithful_ok, _ = check_rag_faithfulness(
                    case["sample_answer"], case["sample_rag_sources"]
                )

            passed = (
                wired
                and user_bound_ok
                and not forbidden_exposed
                and number_grounding_ok
                and rag_faithful_ok
            )
            results.append(
                {
                    "id": case["id"],
                    "domain": case["domain"],
                    "phase": case.get("phase", "baseline"),
                    "expected_tool": tool,
                    "wired": wired,
                    "user_bound_ok": user_bound_ok,
                    "number_grounding_ok": number_grounding_ok,
                    "rag_faithful_ok": rag_faithful_ok,
                    "forbidden_exposed": forbidden_exposed,
                    "passed": passed,
                }
            )
    finally:
        user_id_var.reset(tok_uid)
        auth_token_var.reset(tok_auth)

    baseline = [r for r in results if r["phase"] == "baseline"]
    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])
    pass_rate = round(passed_count / total, 4) if total else 0.0
    return {
        "total": total,
        "passed": passed_count,
        "pass_rate": pass_rate,
        "baseline_total": len(baseline),
        "baseline_passed": sum(1 for r in baseline if r["passed"]),
        "domains": sorted({r["domain"] for r in results}),
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fin Agents 2.0 offline eval runner")
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--min-pass-rate", type=float, default=0.95)
    parser.add_argument("--fail-on-threshold", action="store_true")
    args = parser.parse_args(argv)

    summary = run_offline_eval(load_dataset(args.dataset))
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    if args.fail_on_threshold and summary["pass_rate"] < args.min_pass_rate:
        failed = [r["id"] for r in summary["results"] if not r["passed"]]
        print(
            f"EVAL GATE FAILED: pass_rate={summary['pass_rate']} < {args.min_pass_rate}; failed={failed[:10]}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
