from shared.mcp_ext.client import McpClient  # noqa: F401
from shared.mcp_ext import client as client_mod
from shared.mcp_ext.tools import _MUTATE_TOOLS


def _scoped():
    return client_mod.mcp_client._USER_SCOPED_TOOLS


def test_every_write_tool_requires_user_token():
    missing = [n for n, _, _ in _MUTATE_TOOLS if n not in _scoped()]
    assert missing == []


def test_journal_and_paper_are_user_scoped():
    assert {"create_journal_entry", "place_paper_order"} <= _scoped()
