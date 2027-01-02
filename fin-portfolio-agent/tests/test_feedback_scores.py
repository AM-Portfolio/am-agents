"""Phase 0.1 — user feedback becomes a Langfuse score."""

import asyncio

import pytest

from shared.observability import langfuse_tracer
from shared.observability.feedback import MAX_COMMENT_CHARS, parse_feedback


def test_parse_thumbs_up_and_down():
    up = parse_feedback({"traceId": "t1", "rating": "up"})
    down = parse_feedback({"trace_id": "t2", "thumb": "down", "comment": " too slow "})
    assert up and up.value == 1.0 and up.trace_id == "t1"
    assert down and down.value == 0.0 and down.comment == "too slow"


@pytest.mark.parametrize("raw,expected", [(1, 1.0), (-1, 0.0), (True, 1.0), (False, 0.0), ("+1", 1.0)])
def test_parse_numeric_ratings(raw, expected):
    assert parse_feedback({"traceId": "t", "rating": raw}).value == expected


@pytest.mark.parametrize(
    "payload",
    [None, {}, {"rating": "up"}, {"traceId": "t"}, {"traceId": "t", "rating": "maybe"}, {"traceId": "x" * 200, "rating": 1}],
)
def test_unscorable_payloads_return_none(payload):
    assert parse_feedback(payload) is None


def test_comment_is_truncated():
    fb = parse_feedback({"traceId": "t", "rating": 1, "comment": "a" * 2000})
    assert len(fb.comment) == MAX_COMMENT_CHARS


def test_record_score_disabled_is_noop():
    tracer = langfuse_tracer.FinLangfuseTracer()
    tracer.enabled = False
    assert asyncio.run(tracer.record_score("t", "user_feedback", 1.0)) is False


def test_record_score_enqueues_score_create(monkeypatch):
    async def run():
        langfuse_tracer._trace_queue = asyncio.Queue()
        tracer = langfuse_tracer.FinLangfuseTracer()
        tracer.enabled = True
        ok = await tracer.record_score("trace-9", "user_feedback", 0.0, comment="wrong number")
        event = langfuse_tracer._trace_queue.get_nowait()
        return ok, event

    ok, event = asyncio.run(run())
    langfuse_tracer._trace_queue = None
    assert ok is True
    assert event["type"] == "score-create"
    body = event["body"]
    assert body["traceId"] == "trace-9"
    assert body["name"] == "user_feedback"
    assert body["value"] == 0.0
    assert body["comment"] == "wrong number"


def test_feedback_endpoint_scores_and_stays_backward_compatible(monkeypatch):
    from fastapi.testclient import TestClient

    from am_fin_portfolio_analysis import api

    calls = []

    async def fake_score(trace_id, name, value, *, comment=None):
        calls.append((trace_id, name, value, comment))
        return True

    monkeypatch.setattr(langfuse_tracer.fin_tracer, "record_score", fake_score)
    client = TestClient(api.app)

    ok = client.post("/api/v1/ai/feedback", json={"traceId": "tr-1", "rating": "down", "comment": "wrong"})
    assert ok.status_code == 200
    assert ok.json()["recorded"] is True
    assert calls == [("tr-1", "user_feedback", 0.0, "wrong")]

    legacy = client.post("/api/v1/ai/feedback", json={"message": "hi"})
    assert legacy.status_code == 200
    assert legacy.json()["recorded"] is False
    assert len(calls) == 1
