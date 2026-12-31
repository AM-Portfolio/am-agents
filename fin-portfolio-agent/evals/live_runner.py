"""Live end-to-end eval runner for the Fin AI chat (through the AI gateway).

Unlike evals.runner (offline wiring checks) this sends real prompts to a deployed environment
and checks the user-visible result: HTTP success, no failure text, expected tool use, latency.

Usage (dev only):
    EVAL_BASE_URL=https://am-dev.asrax.in EVAL_USERNAME=... EVAL_PASSWORD=... \
        python -m evals.live_runner --out live_report.json
    # or: EVAL_BEARER_TOKEN=<jwt>

Credentials come from the environment only and are never printed. Use a dedicated eval account.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

DATASET = Path(__file__).parent / "golden_live_qa.json"

# Phrases that mean the user got an error or a "temporary issue" instead of an answer.
FAILURE_PATTERNS = [
    r"couldn'?t fetch that data",
    r"taskgroup",
    r"tool_failed",
    r"agent unavailable",
    r"couldn'?t complete that request",
    r"service (is )?(currently )?(returning an error|timeout|timed out)",
    r"market data (service )?(timeout|issue)",
    r"temporary (market )?data (source )?issue",
    r"abhi fetch nahi",
    r"no market movers",
    r"null\s*/\s*error",
    r"unexpected internal server error",
]
_FAIL_RE = re.compile("|".join(FAILURE_PATTERNS), re.I)


def evaluate_response(case: dict[str, Any], status: int, body: dict[str, Any], seconds: float,
                      max_seconds: float) -> dict[str, Any]:
    """Pure check logic (unit-tested). Returns per-check booleans, failure reasons and pass flag."""
    text = str(body.get("message") or "")
    tools = [str(t) for t in (body.get("toolsUsed") or [])]
    reasons: list[str] = []

    http_ok = status == 200 and body.get("widgetId") != "ERROR"
    if not http_ok:
        reasons.append(f"http_or_widget_error status={status} widget={body.get('widgetId')}")
    m = _FAIL_RE.search(text)
    no_failure_text = m is None
    if m:
        reasons.append(f"failure_text: {m.group(0)!r}")
    if not text.strip():
        no_failure_text = False
        reasons.append("empty_answer")

    expected = case.get("expect_tools_any") or []
    tools_ok = True if not expected else any(t in tools for t in expected)
    if not tools_ok:
        reasons.append(f"expected_tool_missing want_any={expected} used={tools}")

    fast_enough = seconds <= max_seconds
    if not fast_enough:
        reasons.append(f"too_slow {seconds:.1f}s > {max_seconds}s")

    contains = case.get("must_match")
    matches_ok = True if not contains else re.search(contains, text, re.I) is not None
    if not matches_ok:
        reasons.append(f"missing_pattern {contains!r}")

    passed = http_ok and no_failure_text and tools_ok and fast_enough and matches_ok
    return {
        "passed": passed, "http_ok": http_ok, "no_failure_text": no_failure_text,
        "tools_ok": tools_ok, "fast_enough": fast_enough, "matches_ok": matches_ok,
        "reasons": reasons, "tools_used": tools, "seconds": round(seconds, 1),
    }


def _login(client: httpx.Client, base: str) -> str:
    token = os.getenv("EVAL_BEARER_TOKEN", "").strip()
    if token:
        return token
    user, pw = os.getenv("EVAL_USERNAME"), os.getenv("EVAL_PASSWORD")
    if not user or not pw:
        raise SystemExit("Set EVAL_BEARER_TOKEN or EVAL_USERNAME/EVAL_PASSWORD (dedicated eval account).")
    r = client.post(f"{base}/identity/auth/login", json={"username": user, "password": pw, "platform": "web"})
    r.raise_for_status()
    return r.json()["access_token"]


def run(dataset: Path, base: str, only: set[str] | None, domains: set[str] | None) -> dict[str, Any]:
    spec = json.loads(dataset.read_text(encoding="utf-8"))
    default_max = float(spec.get("defaults", {}).get("max_seconds", 40))
    cases = [c for c in spec["cases"]
             if (not only or c["id"] in only) and (not domains or c["domain"] in domains)]
    api = f"{base}/ai/v1/ai"
    results: list[dict[str, Any]] = []
    with httpx.Client(timeout=120) as client:
        headers = {"Authorization": f"Bearer {_login(client, base)}"}
        for case in cases:
            sid = str(uuid.uuid4())
            t0 = time.time()
            status, body = 0, {}
            try:
                r = client.post(f"{api}/chat", headers={**headers, "X-Session-Id": sid},
                                json={"message": case["prompt"], "sessionId": sid})
                status = r.status_code
                body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            except httpx.HTTPError as exc:
                body = {"message": f"Agent unavailable: {type(exc).__name__}"}
            secs = time.time() - t0
            if status == 429:
                results.append({"id": case["id"], "domain": case["domain"], "blocked": "quota_exceeded",
                                "passed": False, "reasons": ["quota_exceeded: eval account needs more quota"]})
                print(f"BLOCKED {case['id']}: quota exceeded")
                break
            res = evaluate_response(case, status, body, secs, float(case.get("max_seconds", default_max)))
            res.update(id=case["id"], domain=case["domain"], trace_id=body.get("traceId"))
            results.append(res)
            print(("PASS " if res["passed"] else "FAIL ") + f"{case['id']} ({res['seconds']}s) "
                  + "; ".join(res["reasons"])[:200])
            try:
                client.delete(f"{api}/sessions/{sid}", headers=headers)
            except httpx.HTTPError:
                pass
    by_domain: dict[str, dict[str, int]] = {}
    for r in results:
        d = by_domain.setdefault(r["domain"], {"total": 0, "passed": 0})
        d["total"] += 1
        d["passed"] += 1 if r["passed"] else 0
    ran = [r for r in results if not r.get("blocked")]
    passed = sum(1 for r in ran if r["passed"])
    return {"base": base, "ran": len(ran), "passed": passed,
            "pass_rate": round(passed / len(ran), 4) if ran else 0.0,
            "blocked": any(r.get("blocked") for r in results), "by_domain": by_domain, "results": results}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fin AI live E2E eval (dev)")
    ap.add_argument("--dataset", type=Path, default=DATASET)
    ap.add_argument("--base", default=os.getenv("EVAL_BASE_URL", "https://am-dev.asrax.in"))
    ap.add_argument("--only", help="comma-separated case ids")
    ap.add_argument("--domains", help="comma-separated domains")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--min-pass-rate", type=float, default=0.9)
    ap.add_argument("--fail-on-threshold", action="store_true")
    a = ap.parse_args(argv)
    if "prod" in a.base and "dev" not in a.base:
        raise SystemExit("Refusing to run live evals against a non-dev base URL.")
    summary = run(a.dataset, a.base.rstrip("/"),
                  set(a.only.split(",")) if a.only else None,
                  set(a.domains.split(",")) if a.domains else None)
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    if a.out:
        a.out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if summary["blocked"]:
        return 2
    return 1 if (a.fail_on_threshold and summary["pass_rate"] < a.min_pass_rate) else 0


if __name__ == "__main__":
    raise SystemExit(main())
