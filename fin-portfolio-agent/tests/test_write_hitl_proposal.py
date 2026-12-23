import asyncio
import json

from shared.actions import propose as P
from shared.actions.confirm_store import confirm_store
from shared.agents import finance_agent as fa
from shared.context.request_context import auth_token_var, trace_id_var, user_id_var
from shared.formatters.intent_formatter import resolve_intent
from shared.schemas.intent import WidgetId


def _call(cid, name, args):
    return {"id": cid, "function": {"name": name, "arguments": json.dumps(args)}}


def _state(calls):
    from langchain_core.messages import AIMessage

    return {
        "messages": [AIMessage(content="", additional_kwargs={"tool_calls": calls})],
        "tools_called": [],
        "final_response": None,
        "tool_data": {},
    }


def test_write_tools_have_tiers_and_no_delete():
    tiers = P.write_tool_tiers()
    assert tiers["create_journal_entry"] == "T1"
    assert tiers["place_paper_order"] == "T1"
    assert tiers["place_order"] == "T3"
    assert not any("delete" in n for n in tiers)


def test_propose_requires_signed_in_user():
    out = json.loads(P.propose_write("create_journal_entry", {}, user_id="anonymous", trace_id="t"))
    assert out["status"] == "error"


def test_tools_node_never_executes_writes_and_proposes_one(monkeypatch):
    ran = []

    async def fake_exec(name, args):
        ran.append(name)
        return "{}"

    monkeypatch.setattr(fa, "execute_tool", fake_exec)
    confirm_store.clear()
    user_id_var.set("user-1")
    auth_token_var.set("Bearer x.y.z")
    trace_id_var.set("trace-hitl-1")
    calls = [
        _call("a", "create_journal_entry", {"symbol": "TCS", "title": "t", "notes": "n"}),
        _call("b", "place_paper_order", {"symbol": "TCS", "side": "BUY", "quantity": 5}),
    ]
    out = asyncio.run(fa.tools_node(_state(calls)))
    assert ran == []  # nothing executed
    msgs = [json.loads(m.content) for m in out["messages"]]
    assert [m["status"] for m in msgs] == ["pending_confirmation", "deferred"]
    token = msgs[0]["confirmToken"]
    pending = confirm_store.get(token)
    assert pending.user_id == "user-1" and pending.tool_name == "create_journal_entry"
    assert "userId" not in pending.args


def test_pending_becomes_action_confirm_widget():
    data = {
        "create_journal_entry": {
            "status": "pending_confirmation",
            "confirmToken": "tok",
            "riskTier": "T1",
            "tool": "create_journal_entry",
            "summary": "s",
            "args": {"symbol": "TCS"},
        }
    }
    wid, params = resolve_intent(["create_journal_entry"], "u", data)
    assert wid == WidgetId.ACTION_CONFIRM
    assert params["confirmToken"] == "tok" and params["riskTier"] == "T1"

def test_propose_requires_login_token_not_just_body_user():
    auth_token_var.set("")
    out = json.loads(P.propose_write("create_journal_entry", {}, user_id="user-1", trace_id="t"))
    assert out["status"] == "error"


def test_paper_order_resolves_paper_portfolio_automatically(monkeypatch):
    monkeypatch.setattr(P, "find_paper_portfolio_id", lambda _h: "paper-123")
    auth_token_var.set("Bearer x.y.z")
    confirm_store.clear()
    out = json.loads(
        P.propose_write(
            "place_paper_order",
            {"symbol": "TCS", "side": "BUY", "quantity": 5, "price": 2533.0},
            user_id="user-1",
            trace_id="t",
        )
    )
    assert out["status"] == "pending_confirmation"
    assert out["args"]["portfolioId"] == "paper-123"


def test_paper_order_without_paper_portfolio_is_an_error(monkeypatch):
    monkeypatch.setattr(P, "find_paper_portfolio_id", lambda _h: None)
    auth_token_var.set("Bearer x.y.z")
    out = json.loads(
        P.propose_write(
            "place_paper_order",
            {"symbol": "TCS", "side": "BUY", "quantity": 5, "price": 1.0},
            user_id="user-1",
            trace_id="t",
        )
    )
    assert out["status"] == "error"


def test_find_paper_portfolio_picks_kind_paper(monkeypatch):
    import httpx

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return [
                {"portfolioId": "b1", "kind": "BROKER"},
                {"portfolioId": "p1", "kind": "PAPER"},
            ]

    monkeypatch.setattr(httpx, "get", lambda *a, **k: R())
    assert P.find_paper_portfolio_id("Bearer x") == "p1"
