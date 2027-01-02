from shared.actions.result_check import tool_failure_message


def test_success_ok():
    assert tool_failure_message('{"id":"1","title":"x"}') is None


def test_tool_failed():
    m = tool_failure_message('{"ok":false,"error":"TOOL_FAILED","message":"400 Bad Request"}')
    assert m and "400 Bad Request" in m


def test_error_key_only():
    assert tool_failure_message({"error": "MCP 'x' failed"}) is not None


def test_oms_rejected_market_closed():
    m = tool_failure_message({"data": {"status": "REJECTED", "rejectReason": "MARKET_CLOSED"}})
    assert m and "market is closed" in m


def test_oms_filled_ok():
    assert tool_failure_message({"data": {"status": "FILLED"}}) is None
