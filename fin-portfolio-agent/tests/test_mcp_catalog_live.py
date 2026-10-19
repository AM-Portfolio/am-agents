"""Live MCP catalog sync — gated by MCP_CATALOG_LIVE=1."""
from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("MCP_CATALOG_LIVE", "").strip().lower() not in {"1", "true", "yes"},
    reason="Set MCP_CATALOG_LIVE=1 with reachable MCP_BASE_URL",
)


@pytest.mark.asyncio
async def test_live_list_tools_and_sync():
    from shared.mcp_ext.catalog import CATALOG_SCHEMAS, boot_mcp_catalog, get_catalog_status
    from shared.mcp_ext.client import mcp_client

    tools = await mcp_client.list_tools()
    assert len(tools) > 100

    status = await boot_mcp_catalog(force=True)
    assert status in {"ready", "degraded"}
    assert get_catalog_status() == status
    assert len(CATALOG_SCHEMAS) > 50
