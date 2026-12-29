import asyncio
import json

import httpx
import pytest

from shared.mcp_ext import client as mc


@pytest.fixture
def cl(monkeypatch):
    c = mc.McpClient()

    async def _healthy():
        return None

    async def _tok(required=False):
        return "tok"

    monkeypatch.setattr(c, "_assert_healthy", _healthy)
    monkeypatch.setattr(c, "_get_token", _tok)
    monkeypatch.setattr(mc, "resolve_mcp_sse_url", lambda: "http://mcp/sse")

    async def _nosleep(_):
        return None

    monkeypatch.setattr(mc.asyncio, "sleep", _nosleep)
    return c


def _group():
    return BaseExceptionGroup("tg", [httpx.ReadError("dropped")])


def test_read_tool_retries_transient_then_succeeds(cl, monkeypatch):
    calls = {"n": 0}

    async def once(url, headers, name, args):
        calls["n"] += 1
        if calls["n"] < 3:
            raise _group()
        return "ok"

    monkeypatch.setattr(cl, "_call_once", once)
    assert asyncio.run(cl.call_tool("get_stock_quote", {"symbol": "TCS"})) == "ok"
    assert calls["n"] == 3


def test_gives_up_after_retries_with_valid_json(cl, monkeypatch):
    async def once(url, headers, name, args):
        raise _group()

    monkeypatch.setattr(cl, "_call_once", once)
    out = json.loads(asyncio.run(cl.call_tool("get_stock_quote", {})))
    assert "failed" in out["error"]


def test_write_not_retried_after_send(cl, monkeypatch):
    calls = {"n": 0}

    async def once(url, headers, name, args):
        calls["n"] += 1
        raise _group()  # raised after the request may have been sent

    monkeypatch.setattr(cl, "_call_once", once)
    asyncio.run(cl.call_tool("place_order", {}))
    assert calls["n"] == 1


def test_write_retried_when_failure_was_before_send(cl, monkeypatch):
    calls = {"n": 0}

    async def once(url, headers, name, args):
        calls["n"] += 1
        if calls["n"] == 1:
            raise mc._PreSendError(_group())
        return "placed"

    monkeypatch.setattr(cl, "_call_once", once)
    assert asyncio.run(cl.call_tool("place_order", {})) == "placed"
    assert calls["n"] == 2


def test_non_transient_error_not_retried(cl, monkeypatch):
    calls = {"n": 0}

    async def once(url, headers, name, args):
        calls["n"] += 1
        raise ValueError("bad args")

    monkeypatch.setattr(cl, "_call_once", once)
    asyncio.run(cl.call_tool("get_stock_quote", {}))
    assert calls["n"] == 1


def test_concurrency_is_bounded(cl, monkeypatch):
    state = {"cur": 0, "max": 0}

    async def once(url, headers, name, args):
        state["cur"] += 1
        state["max"] = max(state["max"], state["cur"])
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        state["cur"] -= 1
        return "ok"

    monkeypatch.setattr(cl, "_call_once", once)
    monkeypatch.setattr(mc, "_mcp_slots", asyncio.Semaphore(3))

    async def run():
        # restore real sleep for the yield points
        return await asyncio.gather(*[cl.call_tool("get_stock_quote", {}) for _ in range(12)])

    real_sleep = asyncio.sleep
    monkeypatch.setattr(mc.asyncio, "sleep", real_sleep)
    assert asyncio.run(run()) == ["ok"] * 12
    assert state["max"] <= 3
