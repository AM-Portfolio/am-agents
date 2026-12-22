import asyncio

from shared.streaming.events import status_event
from shared.streaming.heartbeat import HEARTBEAT, with_heartbeat


def test_status_event_sse_shape():
    line = status_event("Thinking…", "t1").to_sse()
    assert line.startswith("data: ") and '"type": "status"' in line


def test_heartbeat_fires_during_silence_then_passes_items():
    async def slow():
        await asyncio.sleep(0.35)
        yield "a"
        yield "b"

    async def run():
        out = []
        async for x in with_heartbeat(slow(), interval=0.1):
            out.append("HB" if x is HEARTBEAT else x)
        return out

    out = asyncio.run(run())
    assert out.count("HB") >= 2
    assert [x for x in out if x != "HB"] == ["a", "b"]
