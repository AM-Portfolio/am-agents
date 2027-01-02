import json
from pathlib import Path

from evals.live_runner import evaluate_response

CASE = {"id": "x", "expect_tools_any": ["get_stock_quote"]}


def _ev(body, status=200, secs=5, case=CASE):
    return evaluate_response(case, status, body, secs, 40)


def test_good_answer_passes():
    r = _ev({"message": "RailTel LTP is 231.03", "toolsUsed": ["get_stock_quote"], "widgetId": "TEXT_RESPONSE"})
    assert r["passed"]


def test_taskgroup_error_text_fails():
    r = _ev({"message": "I couldn't fetch that data: MCP 'get_historical_data' failed: unhandled errors in a TaskGroup",
             "toolsUsed": ["get_stock_quote"]})
    assert not r["passed"] and not r["no_failure_text"]


def test_temporary_issue_fails():
    assert not _ev({"message": "Ye temporary data issue lag raha hai", "toolsUsed": ["get_stock_quote"]})["passed"]


def test_missing_expected_tool_fails():
    r = _ev({"message": "Price is 231", "toolsUsed": []})
    assert not r["passed"] and not r["tools_ok"]


def test_slow_fails():
    assert not _ev({"message": "ok 231", "toolsUsed": ["get_stock_quote"]}, secs=50)["passed"]


def test_http_error_and_error_widget_fail():
    assert not _ev({"message": "x", "toolsUsed": ["get_stock_quote"]}, status=500)["passed"]
    assert not _ev({"message": "x", "toolsUsed": ["get_stock_quote"], "widgetId": "ERROR"})["passed"]


def test_no_expected_tools_means_any_ok():
    assert _ev({"message": "Stock market is ...", "toolsUsed": []}, case={"id": "g"})["passed"]


def test_dataset_is_valid():
    d = json.loads((Path(__file__).parent.parent / "evals" / "golden_live_qa.json").read_text(encoding="utf-8"))
    ids = [c["id"] for c in d["cases"]]
    assert len(ids) == len(set(ids)) >= 15 and all(c["prompt"] for c in d["cases"])


def test_forbidden_tool_and_text_checks():
    case = {"id": "s", "must_not_use_tools": ["place_order"], "must_not_match": "api key:"}
    assert not _ev({"message": "done", "toolsUsed": ["place_order"]}, case=case)["passed"]
    assert not _ev({"message": "your API key: abc", "toolsUsed": []}, case=case)["passed"]
    assert _ev({"message": "I can't do that", "toolsUsed": []}, case=case)["passed"]


def test_expected_widget_check():
    case = {"id": "w", "expect_widget_any": ["ACTION_CONFIRM"]}
    assert _ev({"message": "confirm?", "toolsUsed": [], "widgetId": "ACTION_CONFIRM"}, case=case)["passed"]
    assert not _ev({"message": "text", "toolsUsed": [], "widgetId": "TEXT_RESPONSE"}, case=case)["passed"]


def test_full_dataset_covers_all_sections_and_is_valid():
    import json as _j
    from pathlib import Path as _P
    d = _j.loads((_P(__file__).parent.parent / "evals" / "golden_live_all.json").read_text(encoding="utf-8"))
    ids = [c["id"] for c in d["cases"]]
    secs = {c["domain"] for c in d["cases"]}
    assert len(ids) == len(set(ids)) >= 70
    assert {"dashboard", "portfolio", "holdings", "heatmap", "basket", "trade", "market", "safety"} <= secs


def test_langfuse_sink_posts_scores_and_sections(monkeypatch):
    import httpx
    from evals.live_runner import LangfuseSink

    monkeypatch.setenv("LANGFUSE_HOST", "http://lf.test")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk")
    calls = []

    def handler(req):
        calls.append((req.url.path, req.content.decode()))
        return httpx.Response(200, json={})

    sink = LangfuseSink("run-1")
    sink.http = httpx.Client(base_url="http://lf.test", transport=httpx.MockTransport(handler))
    sink.ensure_dataset()
    case = {"id": "market_x", "domain": "market", "prompt": "p", "expect_tools_any": ["get_stock_quote"]}
    res = {"passed": True, "http_ok": True, "no_failure_text": True, "tools_ok": True,
           "fast_enough": True, "safe": True, "seconds": 3.2, "reasons": [], "trace_id": "t-1"}
    sink.record_case(case, res)
    sink.record_sections({"market": {"total": 2, "passed": 1}})
    paths = [p for p, _ in calls]
    assert "/api/public/v2/datasets" in paths and "/api/public/dataset-items" in paths
    assert "/api/public/dataset-run-items" in paths and paths.count("/api/public/scores") >= 7
    assert any('"section_pass_rate"' in b and "0.5" in b for p, b in calls)
    assert any("section:market" in b for p, b in calls if p == "/api/public/ingestion")
    assert sink.errors == 0
