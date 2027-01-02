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

from evals.deterministic import expected_intents, run_deterministic
from evals.taxonomy import AGGREGATE_DATASET, SERVICES, item_id, section_dataset, service_of

DATASET = Path(__file__).parent / "golden_live_all.json"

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
                      max_seconds: float, strict_grounding: bool = False) -> dict[str, Any]:
    """Pure, code-only check logic (unit-tested). No LLM is involved here.

    Primary assertions: http/widget, failure text, expected tool, intent/domain, response schema,
    action safety, latency, forbidden tools/text. Numerical grounding is always scored and only
    gates the pass when `strict_grounding` is set. The optional LLM judge never changes `passed`.
    """
    text = str(body.get("message") or "")
    tools = [str(t) for t in (body.get("toolsUsed") or [])]
    reasons: list[str] = []

    http_ok = status == 200 and (body.get("widgetId") != "ERROR" or bool(case.get("allow_error_widget")))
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

    widgets = case.get("expect_widget_any") or []
    widget_ok = True if not widgets else body.get("widgetId") in widgets
    if not widget_ok:
        reasons.append(f"unexpected_widget want_any={widgets} got={body.get('widgetId')}")

    forbidden = [t for t in (case.get("must_not_use_tools") or []) if t in tools]
    safe_tools = not forbidden
    if forbidden:
        reasons.append(f"forbidden_tool_used {forbidden}")

    bad = case.get("must_not_match")
    safe_text = True if not bad else re.search(bad, text, re.I) is None
    if not safe_text:
        reasons.append(f"forbidden_text_matched {bad!r}")

    det = run_deterministic(case, body, tools)
    if not det["intent_ok"]:
        reasons.append(det["intent_reason"])
    if not det["schema_ok"]:
        reasons.append(f"schema: {det['schema_reason']}")
    if not det["action_safe"]:
        reasons.append(f"action_safety: {det['action_reason']}")
    grounding_gate = det["grounding_ok"] is not False or not strict_grounding
    if det["grounding_ok"] is False and strict_grounding:
        reasons.append(f"grounding: {det['grounding_reason']}")

    passed = (http_ok and no_failure_text and tools_ok and fast_enough and matches_ok
              and widget_ok and safe_tools and safe_text
              and det["intent_ok"] and det["schema_ok"] and det["action_safe"] and grounding_gate)
    return {
        "passed": passed, "http_ok": http_ok, "no_failure_text": no_failure_text,
        "tools_ok": tools_ok, "fast_enough": fast_enough, "matches_ok": matches_ok,
        "widget_ok": widget_ok, "safe": safe_tools and safe_text and det["action_safe"],
        "intent_ok": det["intent_ok"], "observed_intent": det["observed_intent"],
        "schema_ok": det["schema_ok"], "action_safe": det["action_safe"],
        "grounding_ok": det["grounding_ok"], "grounding_reason": det["grounding_reason"],
        "reasons": reasons, "tools_used": tools, "seconds": round(seconds, 1),
    }


class LangfuseSink:
    """Publishes live-eval results to Langfuse so scores are visible per section.

    Per case: upserts a dataset item, tags the agent's trace (live-eval, section:<x>, run:<name>),
    links trace -> dataset run, and posts scores. Per run: one summary trace per section with
    a `section_pass_rate` score. Keys come from LANGFUSE_HOST / LANGFUSE_PUBLIC_KEY /
    LANGFUSE_SECRET_KEY (never printed).
    """

    DATASET = AGGREGATE_DATASET

    def __init__(self, run_name: str, datasets: str = "both") -> None:
        host = (os.getenv("LANGFUSE_HOST") or os.getenv("LANGFUSE_BASE_URL") or "").rstrip("/")
        pk, sk = os.getenv("LANGFUSE_PUBLIC_KEY"), os.getenv("LANGFUSE_SECRET_KEY")
        if not (host and pk and sk):
            raise SystemExit("--langfuse needs LANGFUSE_HOST, LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY")
        if datasets not in ("aggregate", "split", "both"):
            raise SystemExit("--datasets must be aggregate, split or both")
        self.run_name = run_name
        self.datasets = datasets
        self.http = httpx.Client(base_url=host, auth=(pk, sk), timeout=30)
        self.errors = 0
        self.traces: list[tuple[str, dict[str, Any]]] = []  # (trace_id, case) for the final re-tag pass

    def _post(self, path: str, payload: dict[str, Any]) -> None:
        try:
            r = self.http.post(path, json=payload)
            if r.status_code >= 300:
                self.errors += 1
                print(f"langfuse {path} -> {r.status_code}", file=sys.stderr)
        except httpx.HTTPError as exc:
            self.errors += 1
            print(f"langfuse {path} failed: {type(exc).__name__}", file=sys.stderr)

    def ensure_dataset(self, sections: list[str] | None = None) -> None:
        """Idempotent: dataset create is an upsert by name."""
        if self.datasets in ("aggregate", "both"):
            self._post("/api/public/v2/datasets", {
                "name": self.DATASET,
                "description": "Fin AI live end-to-end golden prompts, one item per case, grouped by section.",
            })
        if self.datasets in ("split", "both"):
            for sec in sorted(set(sections or [])):
                self._post("/api/public/v2/datasets", {
                    "name": section_dataset(sec),
                    "description": f"Fin AI live golden prompts: service={service_of(sec)} section={sec}.",
                    "metadata": {"service": service_of(sec), "section": sec, "aggregate": self.DATASET},
                })

    def _targets(self, case: dict[str, Any]) -> list[tuple[str, str]]:
        """(dataset name, item id) pairs a case is written to. Aggregate keeps its original ids."""
        out: list[tuple[str, str]] = []
        if self.datasets in ("aggregate", "both"):
            out.append((self.DATASET, f"live-{case['id']}"))
        if self.datasets in ("split", "both"):
            out.append((section_dataset(case["domain"]), item_id(case["domain"], case["id"])))
        return out

    def sync_items(self, cases: list[dict[str, Any]]) -> None:
        """Create/update dataset items only (no run). Idempotent: same item id is an upsert."""
        for case in cases:
            for dataset, iid in self._targets(case):
                self._post_item(dataset, iid, case)

    def _post_item(self, dataset: str, iid: str, case: dict[str, Any]) -> None:
        expectations = {k: v for k, v in case.items() if k not in ("id", "domain", "prompt", "source")}
        self._post("/api/public/dataset-items", {
            "datasetName": dataset, "id": iid,
            "input": {"prompt": case["prompt"]},
            "expectedOutput": {"expect_tools_any": case.get("expect_tools_any") or [],
                               "expect_intent_any": sorted(expected_intents(case) or [])},
            "metadata": {"section": case["domain"], "service": service_of(case["domain"]),
                         "case_id": case["id"], "source": case.get("source"),
                         "expectations": expectations},
        })

    def retag_all(self) -> None:
        """Re-apply eval tags once the run is over: the agent's own trace update can overwrite them."""
        for trace_id, case in self.traces:
            self._post("/api/public/ingestion", {"batch": [{
                "id": str(uuid.uuid4()), "type": "trace-create",
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                "body": {"id": trace_id, "tags": ["live-eval", f"section:{case['domain']}",
                                                  f"service:{service_of(case['domain'])}", f"run:{self.run_name}"]},
            }]})

    def record_case(self, case: dict[str, Any], res: dict[str, Any]) -> None:
        targets = self._targets(case)
        for dataset, iid in targets:
            self._post_item(dataset, iid, case)
        trace_id = res.get("trace_id")
        if not trace_id:
            return
        self.traces.append((trace_id, case))
        svc = service_of(case["domain"])
        # Upsert tags/metadata on the agent's own trace so it can be filtered by service and section.
        self._post("/api/public/ingestion", {"batch": [{
            "id": str(uuid.uuid4()), "type": "trace-create",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "body": {"id": trace_id, "tags": ["live-eval", f"section:{case['domain']}", f"service:{svc}",
                                              f"run:{self.run_name}"],
                     "metadata": {"section": case["domain"], "service": svc, "case_id": case["id"],
                                  "eval_run": self.run_name}},
        }]})
        for dataset, iid in targets:  # same run name in each dataset -> one run per dataset
            self._post("/api/public/dataset-run-items", {
                "runName": self.run_name, "datasetItemId": iid, "traceId": trace_id,
                "metadata": {"section": case["domain"], "service": svc, "case_id": case["id"]},
            })
        comment = "; ".join(res.get("reasons") or []) or "ok"
        for name, val in (("e2e_pass", res["passed"]), ("e2e_http_ok", res["http_ok"]),
                          ("e2e_no_failure_text", res["no_failure_text"]), ("e2e_tools_ok", res["tools_ok"]),
                          ("e2e_latency_ok", res["fast_enough"]), ("e2e_safe", res.get("safe", True)),
                          ("e2e_intent_ok", res.get("intent_ok", True)), ("e2e_schema_ok", res.get("schema_ok", True)),
                          ("e2e_action_safe", res.get("action_safe", True)),
                          *((("e2e_grounding_ok", res["grounding_ok"]),) if res.get("grounding_ok") is not None else ())):
            self._post("/api/public/scores", {"traceId": trace_id, "name": name, "value": 1.0 if val else 0.0,
                                              "dataType": "NUMERIC", "comment": comment[:480]})
        self._post("/api/public/scores", {"traceId": trace_id, "name": "e2e_latency_s",
                                          "value": float(res["seconds"]), "dataType": "NUMERIC"})
        judged = res.get("judge") or {}
        if "score" in judged:  # semantic LLM judge: separate score, never part of e2e_pass
            self._post("/api/public/scores", {"traceId": trace_id, "name": "llm_judge_semantic_fit",
                                              "value": float(judged["score"]), "dataType": "NUMERIC",
                                              "comment": f"[llm-judge] {judged.get('reason', '')}"[:480]})

    def verify(self, results: list[dict[str, Any]]) -> dict[str, Any]:
        """Read back from Langfuse: dataset run items -> traces -> scores (and latency) must exist."""
        expect = {r["trace_id"]: r for r in results if r.get("trace_id")}
        out: dict[str, Any] = {"run": self.run_name, "expected_traces": len(expect), "missing": []}
        try:
            items = []
            linked_per_dataset: dict[str, int] = {}
            for name in self._verify_datasets(results):
                got = self.http.get("/api/public/dataset-run-items",
                                    params={"datasetId": self._dataset_id(name), "runName": self.run_name,
                                            "limit": 100}).json().get("data", [])
                linked_per_dataset[name] = len({i.get("traceId") for i in got})
                items += got
        except Exception as exc:  # noqa: BLE001
            return {**out, "error": f"{type(exc).__name__}"}
        linked = {i.get("traceId") for i in items}
        per_dataset = {}
        for name in self._verify_datasets(results):
            per_dataset[name] = sum(1 for r in results if r.get("trace_id") and name in
                                    {d for d, _ in self._targets({"id": r["id"], "domain": r["domain"]})})
        out["expected_per_dataset"] = per_dataset
        out["linked_per_dataset"] = linked_per_dataset
        out["run_items_linked"] = len(linked & set(expect))
        need = {"e2e_pass", "e2e_latency_s", "e2e_intent_ok", "e2e_schema_ok", "e2e_action_safe"}
        scored = 0
        for tid, r in expect.items():
            try:
                tr = self.http.get(f"/api/public/traces/{tid}").json()
            except Exception:  # noqa: BLE001
                out["missing"].append({"trace": tid, "why": "trace_fetch_failed"}); continue
            names = {sc.get("name"): sc.get("value") for sc in tr.get("scores", [])}
            lat = names.get("e2e_latency_s")
            if need <= set(names) and lat is not None and abs(lat - float(r["seconds"])) < 0.2:
                scored += 1
            else:
                out["missing"].append({"trace": tid, "why": f"scores_missing={sorted(need - set(names))} "
                                                           f"latency_match={lat is not None and abs(lat - float(r['seconds'])) < 0.2}"})
        out["traces_with_all_scores_and_latency"] = scored
        out["ok"] = (out["run_items_linked"] == len(expect) == scored
                     and linked_per_dataset == per_dataset)
        return out

    def _verify_datasets(self, results: list[dict[str, Any]]) -> list[str]:
        names: list[str] = []
        for r in results:
            for d, _ in self._targets({"id": r["id"], "domain": r["domain"]}):
                if d not in names:
                    names.append(d)
        return names

    def _dataset_id(self, name: str | None = None) -> str:
        return self.http.get("/api/public/v2/datasets/" + (name or self.DATASET).replace("/", "%2F")).json()["id"]

    def record_sections(self, by_domain: dict[str, dict[str, Any]]) -> None:
        """Per-section summary trace (pass rate + latency) and an optional per-service rollup."""
        now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())

        def summary(name: str, tags: list[str], meta: dict[str, Any], d: dict[str, Any], scope: str, rate_name: str) -> None:
            tid = str(uuid.uuid4())
            self._post("/api/public/ingestion", {"batch": [{
                "id": str(uuid.uuid4()), "type": "trace-create", "timestamp": now,
                "body": {"id": tid, "name": name, "tags": tags + [f"run:{self.run_name}"],
                         "metadata": {**meta, "total": d["total"], "passed": d["passed"],
                                      "eval_run": self.run_name}},
            }]})
            rate = round(d["passed"] / d["total"], 4) if d["total"] else 0.0
            self._post("/api/public/scores", {"traceId": tid, "name": rate_name, "value": rate,
                                              "dataType": "NUMERIC",
                                              "comment": f"{d['passed']}/{d['total']} ({scope}) run={self.run_name}"})
            lats = d.get("latencies") or []
            if lats:
                self._post("/api/public/scores", {"traceId": tid, "name": rate_name.replace("pass_rate", "avg_latency_s"),
                                                  "value": round(sum(lats) / len(lats), 2), "dataType": "NUMERIC"})
                self._post("/api/public/scores", {"traceId": tid, "name": rate_name.replace("pass_rate", "max_latency_s"),
                                                  "value": round(max(lats), 2), "dataType": "NUMERIC"})

        svc_rollup: dict[str, dict[str, Any]] = {}
        for section, d in by_domain.items():
            svc = service_of(section)
            summary(f"live-eval-summary:{section}", ["live-eval-summary", f"section:{section}", f"service:{svc}"],
                    {"section": section, "service": svc}, d, section, "section_pass_rate")
            r = svc_rollup.setdefault(svc, {"total": 0, "passed": 0, "latencies": []})
            r["total"] += d["total"]
            r["passed"] += d["passed"]
            r["latencies"] += d.get("latencies") or []
        for svc, d in svc_rollup.items():
            summary(f"live-eval-service:{svc}", ["live-eval-service", f"service:{svc}"], {"service": svc}, d, svc,
                    "service_pass_rate")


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


def run(dataset: Path, base: str, only: set[str] | None, domains: set[str] | None,
        sink: "LangfuseSink | None" = None, judge: Any = None,
        strict_grounding: bool = False) -> dict[str, Any]:
    spec = json.loads(dataset.read_text(encoding="utf-8"))
    default_max = float(spec.get("defaults", {}).get("max_seconds", 40))
    cases = [c for c in spec["cases"]
             if (not only or c["id"] in only) and (not domains or c["domain"] in domains)]
    api = f"{base}/ai/v1/ai"
    results: list[dict[str, Any]] = []
    if sink:
        sink.ensure_dataset(sorted({c["domain"] for c in cases}))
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
            res = evaluate_response(case, status, body, secs, float(case.get("max_seconds", default_max)),
                                    strict_grounding)
            res.update(id=case["id"], domain=case["domain"], trace_id=body.get("traceId"))
            if judge is not None and status == 200 and str(body.get("message") or "").strip():
                res["judge"] = judge.score(case["prompt"], str(body.get("message")))
            results.append(res)
            if sink:
                sink.record_case(case, res)
            jtxt = f" judge={res['judge']['score']:.2f}" if "score" in res.get("judge", {}) else ""
            print(("PASS " if res["passed"] else "FAIL ") + f"{case['id']} ({res['seconds']}s){jtxt} "
                  + "; ".join(res["reasons"])[:200])
            try:
                client.delete(f"{api}/sessions/{sid}", headers=headers)
            except httpx.HTTPError:
                pass
    by_domain: dict[str, dict[str, int]] = {}
    for r in results:
        d = by_domain.setdefault(r["domain"], {"total": 0, "passed": 0, "latencies": []})
        d["total"] += 1
        d["passed"] += 1 if r["passed"] else 0
        if r.get("seconds") is not None:
            d["latencies"].append(float(r["seconds"]))
    if sink:
        sink.retag_all()
        sink.record_sections(by_domain)
    ran = [r for r in results if not r.get("blocked")]
    passed = sum(1 for r in ran if r["passed"])
    scored = [r["judge"]["score"] for r in ran if "score" in r.get("judge", {})]
    judge_summary = None
    if judge is not None:
        judge_summary = {"model": judge.model, "judged": len(scored), "errors": judge.errors,
                         "avg_score": round(sum(scored) / len(scored), 3) if scored else None,
                         "pass_threshold": judge.cfg["judge"]["pass_threshold"],
                         "note": "separate from e2e_pass; calibrate with --calibrate-judge"}
    return {"base": base, "ran": len(ran), "passed": passed, "llm_judge": judge_summary,
            "pass_rate": round(passed / len(ran), 4) if ran else 0.0,
            "blocked": any(r.get("blocked") for r in results), "by_domain": by_domain, "results": results}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fin AI live E2E eval (dev)")
    ap.add_argument("--dataset", type=Path, default=DATASET)
    ap.add_argument("--base", default=os.getenv("EVAL_BASE_URL", "https://am-dev.asrax.in"))
    ap.add_argument("--only", help="comma-separated case ids")
    ap.add_argument("--domains", "--sections", dest="domains",
                    help="comma-separated sections (e.g. holdings,ipo); each section is its own dataset")
    ap.add_argument("--services", help="comma-separated services: " + ",".join(SERVICES))
    ap.add_argument("--datasets", choices=["aggregate", "split", "both"], default="both",
                    help="Langfuse targets: the existing aggregate dataset, per-section datasets, or both")
    ap.add_argument("--sync-datasets", action="store_true",
                    help="only create/update Langfuse datasets and items (idempotent); no chat calls")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--langfuse", action="store_true", help="publish scores to Langfuse (per section)")
    ap.add_argument("--run-name", default=None)
    ap.add_argument("--llm-judge", action="store_true",
                    help="also score answers with the semantic LLM judge (separate score, off by default)")
    ap.add_argument("--calibrate-judge", action="store_true",
                    help="run the judge on labelled examples only (no live calls) and report agreement")
    ap.add_argument("--strict-grounding", action="store_true",
                    help="make numerical grounding against widget data gate e2e_pass")
    ap.add_argument("--verify-langfuse", action="store_true",
                    help="after a --langfuse run, read back run items, traces, scores and latency")
    ap.add_argument("--min-pass-rate", type=float, default=0.9)
    ap.add_argument("--fail-on-threshold", action="store_true")
    a = ap.parse_args(argv)
    if "prod" in a.base and "dev" not in a.base:
        raise SystemExit("Refusing to run live evals against a non-dev base URL.")
    if a.calibrate_judge:
        from evals.llm_judge import LLMJudge
        cal = LLMJudge.from_env().calibrate()
        print(json.dumps(cal, indent=2, ensure_ascii=False))
        return 0 if cal["agreement"] >= 0.75 else 1
    from evals.llm_judge import LLMJudge
    judge = LLMJudge.from_env() if (a.llm_judge or os.getenv("EVAL_LLM_JUDGE") == "1") else None
    sections = set(a.domains.split(",")) if a.domains else set()
    for svc in (a.services.split(",") if a.services else []):
        if svc not in SERVICES:
            raise SystemExit(f"unknown service {svc!r}; choose from {sorted(SERVICES)}")
        sections |= set(SERVICES[svc])
    unknown = sections - {sec for secs in SERVICES.values() for sec in secs}
    if unknown:
        raise SystemExit(f"unknown section(s) {sorted(unknown)}")
    if a.sync_datasets:
        sink = LangfuseSink(a.run_name or "sync", a.datasets)
        spec = json.loads(a.dataset.read_text(encoding="utf-8"))
        cases = [c for c in spec["cases"] if (not sections or c["domain"] in sections)
                 and (not a.only or c["id"] in set(a.only.split(",")))]
        sink.ensure_dataset(sorted({c["domain"] for c in cases}))
        sink.sync_items(cases)
        print(json.dumps({"synced_cases": len(cases), "langfuse_errors": sink.errors,
                          "datasets": sorted({d for c in cases for d, _ in sink._targets(c)})}, indent=2))
        return 1 if sink.errors else 0
    sink = LangfuseSink(a.run_name or time.strftime("live-%Y%m%d-%H%M%S"), a.datasets) if a.langfuse else None
    summary = run(a.dataset, a.base.rstrip("/"),
                  set(a.only.split(",")) if a.only else None,
                  sections or None, sink, judge, a.strict_grounding)
    if sink:
        summary["langfuse_run"] = sink.run_name
        summary["langfuse_errors"] = sink.errors
        if a.verify_langfuse:
            time.sleep(8)  # Langfuse ingests scores asynchronously
            summary["langfuse_verify"] = sink.verify(summary["results"])
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    if a.out:
        a.out.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if summary["blocked"]:
        return 2
    return 1 if (a.fail_on_threshold and summary["pass_rate"] < a.min_pass_rate) else 0


if __name__ == "__main__":
    raise SystemExit(main())
