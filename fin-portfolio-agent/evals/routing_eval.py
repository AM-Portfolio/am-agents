"""Measure domain-routing correctness, prompt size and latency (DEV only, offline of the agent).

Compares prompt variants on evals/routing_cases.json with deterministic assertions (expected domain from the
closed set). Variants:
  rules      - the deterministic pre-router only (coverage and accuracy when it decides)
  llm        - the tool-free router prompt on the fin-llm (dev LiteLLM), prompt file selectable
  pipeline   - rules first, LLM for the rest (what production does), computed from the two above

Env (never printed): EVAL_JUDGE_BASE_URL, EVAL_JUDGE_API_KEY (OpenAI-compatible dev endpoint), EVAL_JUDGE_MODEL.
Usage:
  python -m evals.routing_eval --prompt baseline --out base.json
  python -m evals.routing_eval --prompt current  --out new.json
  python -m evals.routing_eval --compare base.json new.json
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

from shared.agents.domain_router import priority_pick, route_by_rules
from shared.prompts.router import PRIORITY  # noqa: F401
from shared.prompts.router import ALLOWED, parse_router_output, render_router_prompt

HERE = Path(__file__).parent
CASES = HERE / "routing_cases.json"
BASELINE_PROMPT = HERE / "prompt_baselines" / "router_v1.txt"


def _ok(case: dict[str, Any], domain: str | None) -> bool:
    return domain is not None and (domain == case["expected"] or domain in case.get("also_ok", []))


def _user_block(case: dict[str, Any]) -> str:
    convo = "".join(f'{m["role"]}: {m["content"][:300]}\n' for m in case["history"][-2:])
    return (f"Recent conversation:\n{convo}\n" if convo else "") + f"User message: {case['message']}"


def _call_llm(system: str, case: dict[str, Any], model: str) -> dict[str, Any]:
    t0 = time.time()
    try:
        with httpx.Client(base_url=os.environ["EVAL_JUDGE_BASE_URL"].rstrip("/"), timeout=120,
                          headers={"Authorization": "Bearer " + os.environ["EVAL_JUDGE_API_KEY"]}) as c:
            r = c.post("/chat/completions", json={
                "model": model, "temperature": 0.0, "max_tokens": 2500,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": _user_block(case)}]})
            r.raise_for_status()
            d = r.json()
        msg = d["choices"][0]["message"]
        text = str(msg.get("content") or "")
        usage = d.get("usage") or {}
        return {"domain": parse_router_output(text), "raw": text[:120], "latency_s": round(time.time() - t0, 2),
                "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens")}
    except Exception as exc:  # noqa: BLE001
        return {"domain": None, "raw": f"ERR {type(exc).__name__}", "latency_s": round(time.time() - t0, 2)}


def run(prompt_name: str, workers: int = 4) -> dict[str, Any]:
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    system = (BASELINE_PROMPT.read_text(encoding="utf-8") if prompt_name == "baseline"
              else render_router_prompt())
    model = os.getenv("EVAL_JUDGE_MODEL", "fin-llm")
    with ThreadPoolExecutor(max_workers=workers) as ex:
        llm = list(ex.map(lambda c: _call_llm(system, c, model), cases))
    rows = []
    for case, res in zip(cases, llm):
        rule_dom, hits = route_by_rules(case["message"])
        if prompt_name == "baseline" and hits:  # v1 behaviour: the first keyword hit in priority order decided
            rule_dom = priority_pick(hits)
        pipeline = rule_dom if rule_dom else res["domain"]
        rows.append({"id": case["id"], "category": case["category"], "expected": case["expected"],
                     "rules": rule_dom, "rule_hits": list(hits), "llm": res["domain"], "pipeline": pipeline,
                     "llm_ok": _ok(case, res["domain"]), "rules_ok": _ok(case, rule_dom) if rule_dom else None,
                     "pipeline_ok": _ok(case, pipeline), "latency_s": res["latency_s"],
                     "prompt_tokens": res.get("prompt_tokens"), "raw": res["raw"]})
    return {"prompt": prompt_name, "model": model, "prompt_chars": len(system), "summary": summarize(rows), "rows": rows}


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    decided = [r for r in rows if r["rules"]]
    lats = sorted(r["latency_s"] for r in rows)
    toks = [r["prompt_tokens"] for r in rows if r["prompt_tokens"]]
    by_cat: dict[str, dict[str, Any]] = {}
    for r in rows:
        d = by_cat.setdefault(r["category"], {"n": 0, "llm_ok": 0, "pipeline_ok": 0})
        d["n"] += 1
        d["llm_ok"] += r["llm_ok"]
        d["pipeline_ok"] += r["pipeline_ok"]
    return {
        "cases": n,
        "llm_accuracy": round(sum(r["llm_ok"] for r in rows) / n, 3),
        "llm_strict_accuracy": round(sum(1 for r in rows if r["llm"] == r["expected"]) / n, 3),
        "llm_invalid_or_error": sum(1 for r in rows if r["llm"] not in ALLOWED),
        "rules_coverage": round(len(decided) / n, 3),
        "rules_accuracy_when_decided": round(sum(1 for r in decided if r["rules_ok"]) / len(decided), 3) if decided else None,
        "rules_wrong": [r["id"] for r in decided if not r["rules_ok"]],
        "pipeline_accuracy": round(sum(r["pipeline_ok"] for r in rows) / n, 3),
        "pipeline_wrong": [r["id"] for r in rows if not r["pipeline_ok"]],
        "llm_latency_p50_s": round(statistics.median(lats), 1),
        "llm_latency_p95_s": lats[min(n - 1, int(n * 0.95))],
        "router_prompt_tokens_avg": round(sum(toks) / len(toks)) if toks else None,
        "by_category": by_cat,
    }


def compare(a: Path, b: Path) -> None:
    A, B = (json.loads(p.read_text(encoding="utf-8")) for p in (a, b))
    keys = ["llm_accuracy", "llm_strict_accuracy", "llm_invalid_or_error", "rules_coverage",
            "rules_accuracy_when_decided", "pipeline_accuracy", "llm_latency_p50_s", "llm_latency_p95_s",
            "router_prompt_tokens_avg"]
    print(f"{'metric':32}{A['prompt']:>12}{B['prompt']:>12}")
    print(f"{'prompt_chars':32}{A['prompt_chars']:>12}{B['prompt_chars']:>12}")
    for k in keys:
        print(f"{k:32}{str(A['summary'][k]):>12}{str(B['summary'][k]):>12}")
    for cat in A["summary"]["by_category"]:
        x, y = A["summary"]["by_category"][cat], B["summary"]["by_category"].get(cat, {})
        print(f"  {cat:14} pipeline {x['pipeline_ok']}/{x['n']} -> {y.get('pipeline_ok')}/{y.get('n')}   "
              f"llm {x['llm_ok']}/{x['n']} -> {y.get('llm_ok')}/{y.get('n')}")
    print("pipeline wrong before:", A["summary"]["pipeline_wrong"])
    print("pipeline wrong after :", B["summary"]["pipeline_wrong"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", choices=["baseline", "current"], default="current")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--compare", nargs=2, type=Path)
    a = ap.parse_args()
    if a.compare:
        compare(*a.compare)
        return 0
    if not (os.getenv("EVAL_JUDGE_BASE_URL") and os.getenv("EVAL_JUDGE_API_KEY")):
        raise SystemExit("needs EVAL_JUDGE_BASE_URL and EVAL_JUDGE_API_KEY (dev endpoint)")
    res = run(a.prompt, a.workers)
    print(json.dumps(res["summary"], indent=1, ensure_ascii=False))
    if a.out:
        a.out.write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
