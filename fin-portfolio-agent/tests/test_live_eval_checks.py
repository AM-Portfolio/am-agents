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
