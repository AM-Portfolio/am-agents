"""Keep SSE connections alive while a slow step (an LLM call) produces nothing."""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator

HEARTBEAT = object()
SSE_KEEPALIVE = ": keep-alive\n\n"  # SSE comment line; clients ignore it


async def with_heartbeat(source: AsyncIterator[Any], interval: float = 10.0) -> AsyncIterator[Any]:
    """Yield items from `source`, and HEARTBEAT every `interval`s of silence."""
    it = source.__aiter__()
    pending: asyncio.Future | None = None
    try:
        while True:
            if pending is None:
                pending = asyncio.ensure_future(it.__anext__())
            done, _ = await asyncio.wait({pending}, timeout=interval)
            if not done:
                yield HEARTBEAT
                continue
            task, pending = pending, None
            try:
                item = task.result()
            except StopAsyncIteration:
                return
            yield item
    finally:
        if pending is not None:
            pending.cancel()
