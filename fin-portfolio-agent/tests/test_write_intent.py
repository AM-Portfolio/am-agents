from shared.agents.write_intent import ensure_write_tools
from shared.core.config import settings


def _t(n):
    return {"type": "function", "function": {"name": n}}


REG = [_t("get_portfolio_summary"), _t("place_paper_order"), _t("create_journal_entry"),
       _t("create_watchlist"), _t("add_watchlist_item"), _t("update_journal_entry")]


def names(ts):
    return [t["function"]["name"] for t in ts]


def test_buy_adds_paper_order(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    out = ensure_write_tools("buy 2 tcs share", [_t("get_portfolio_summary")], REG)
    assert "place_paper_order" in names(out)


def test_no_duplicates(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    out = ensure_write_tools("sell tcs", [_t("place_paper_order")], REG)
    assert names(out).count("place_paper_order") == 1


def test_writes_disabled(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", False)
    assert names(ensure_write_tools("buy tcs", [], REG)) == []


def test_read_question_unchanged(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    assert names(ensure_write_tools("what is my portfolio value", [], REG)) == []


def test_journal_and_watchlist(monkeypatch):
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    assert "create_journal_entry" in names(ensure_write_tools("add a journal note", [], REG))
    assert "add_watchlist_item" in names(ensure_write_tools("put INFY on my watchlist", [], REG))


def test_live_order_hidden_for_plain_buy():
    from shared.agents.write_intent import drop_live_order_tools
    ts = [_t("place_order"), _t("place_paper_order"), _t("cancel_order")]
    assert names(drop_live_order_tools("buy 2 tcs share", ts)) == ["place_paper_order"]
    assert len(drop_live_order_tools("place a live order for tcs", ts)) == 3


def test_basket_wording_offers_draft_and_hides_real_basket(monkeypatch):
    from shared.agents.write_intent import drop_live_order_tools
    monkeypatch.setattr(settings, "AI_WRITE_TOOLS_ENABLED", True)
    reg = [_t("create_basket_draft"), _t("update_basket_draft"), _t("create_basket")]
    tools = ensure_write_tools("create a basket with 2 tcs", [_t("create_basket")], reg)
    tools = drop_live_order_tools("create a basket with 2 tcs", tools)
    assert names(tools) == ["create_basket_draft", "update_basket_draft"]
