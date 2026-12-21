"""Phase 4 tests: LiteLLM embeddings, Qdrant RAG collections, hybrid citations, expiry, and fail-closed user isolation."""
from __future__ import annotations

import base64
import json
import time

import pytest

from shared.context.request_context import auth_token_var, user_id_var
from shared.prompts.system import get_system_prompt
from shared.rag.embeddings import embeddings_client
from shared.rag.ingest import ingest_journal_note, ingest_knowledge_docs, ingest_market_research
from shared.rag.retriever import retrieve_financial_knowledge
from shared.rag.store import (
    COLLECTION_KNOWLEDGE_KB,
    COLLECTION_MARKET_RESEARCH,
    COLLECTION_USER_MEMORY,
    UserIsolationError,
    rag_store,
)


def _fake_vec(text: str) -> list[float]:
    """Deterministic 4-dim toy embedding for offline unit tests."""
    lower = text.lower()
    return [
        1.0 if "ltcg" in lower or "tax" in lower else 0.1,
        1.0 if "reliance" in lower or "earnings" in lower else 0.1,
        1.0 if "journal" in lower or "mistake" in lower or "fomo" in lower else 0.1,
        1.0 if "health" in lower or "score" in lower else 0.1,
    ]


def _jwt_with_sub(sub: str) -> str:
    h = base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode()).decode().rstrip("=")
    p = base64.urlsafe_b64encode(json.dumps({"sub": sub}).encode()).decode().rstrip("=")
    return f"Bearer {h}.{p}.sig"


@pytest.fixture(autouse=True)
def _reset_rag(monkeypatch):
    rag_store.clear()
    rag_store._qdrant = None
    rag_store._qdrant_checked = True
    embeddings_client.clear_cache()

    async def _mock_embed_texts(texts, *, model=None):
        return [_fake_vec(t) for t in texts]

    async def _mock_embed_query(query, *, model=None):
        return _fake_vec(query)

    monkeypatch.setattr(embeddings_client, "embed_texts", _mock_embed_texts)
    monkeypatch.setattr(embeddings_client, "embed_query", _mock_embed_query)


@pytest.mark.asyncio
async def test_knowledge_kb_hybrid_search_returns_mandatory_citations():
    count = await ingest_knowledge_docs(
        [
            {
                "doc_id": "tax-ltcg-1",
                "title": "Indian Equity LTCG Tax Rules",
                "source": "docs://tax/ltcg-india",
                "section": "Section 112A",
                "as_of": "2026-04-01",
                "text": "Long-term capital gains (LTCG) on listed equity held over 12 months are taxed above ₹1.25 lakh.",
            },
            {
                "doc_id": "am-health-1",
                "title": "AM Portfolio Health Score",
                "source": "docs://am/health-score",
                "section": "Methodology",
                "as_of": "2026-04-01",
                "text": "AM computes portfolio health score from diversification, volatility, and sector balance.",
            },
        ]
    )
    assert count == 2

    raw = await retrieve_financial_knowledge("What does LTCG tax mean in India?", collection=COLLECTION_KNOWLEDGE_KB)
    data = json.loads(raw)
    assert data["count"] >= 1
    top = data["results"][0]
    assert top["docId"] == "tax-ltcg-1"
    assert top["citation"]["source"] == "docs://tax/ltcg-india"
    assert top["citation"]["title"] == "Indian Equity LTCG Tax Rules"
    assert len(data["citations"]) == data["count"]


@pytest.mark.asyncio
async def test_market_research_filters_expired_documents():
    now = time.time()
    await ingest_market_research(
        [
            {
                "doc_id": "res-expired",
                "title": "Old Reliance Earnings Brief",
                "source": "research://reliance/q1-old",
                "text": "Reliance earnings brief from last year.",
                "expires_at": now - 60,
            },
            {
                "doc_id": "res-fresh",
                "title": "Latest Reliance Earnings Brief",
                "source": "research://reliance/q4-latest",
                "text": "Reliance earnings brief fresh for current quarter.",
                "expires_at": now + 86400,
            },
        ]
    )

    raw = await retrieve_financial_knowledge("Reliance earnings", collection=COLLECTION_MARKET_RESEARCH)
    data = json.loads(raw)
    ids = [r["docId"] for r in data["results"]]
    assert "res-fresh" in ids
    assert "res-expired" not in ids


@pytest.mark.asyncio
async def test_user_memory_cross_user_leak_fails_closed():
    await ingest_journal_note(
        user_id="user-alice",
        entry_id="j-1",
        text="My biggest mistake was FOMO buying breakout stocks without a stop loss.",
        title="Alice Journal #1",
    )
    await ingest_journal_note(
        user_id="user-bob",
        entry_id="j-2",
        text="Bob journal note: never average down on losing F&O positions.",
        title="Bob Journal #1",
    )

    # 1. Anonymous / missing JWT must FAIL CLOSED
    tok_auth = auth_token_var.set("")
    tok_uid = user_id_var.set("anonymous")
    try:
        raw_anon = await retrieve_financial_knowledge("FOMO mistake", collection=COLLECTION_USER_MEMORY)
        anon_data = json.loads(raw_anon)
        assert anon_data["error"] == "USER_ISOLATION_REQUIRED"
        assert anon_data["results"] == []

        with pytest.raises(UserIsolationError):
            rag_store.search_hybrid(
                collection=COLLECTION_USER_MEMORY,
                query="FOMO mistake",
                query_vector=_fake_vec("FOMO mistake"),
                user_id="",
            )
    finally:
        auth_token_var.reset(tok_auth)
        user_id_var.reset(tok_uid)

    # 2. Bob searching with Alice's exact keywords MUST NEVER see Alice's note
    tok_auth = auth_token_var.set(_jwt_with_sub("user-bob"))
    tok_uid = user_id_var.set("user-alice")  # even if context var were stale, JWT sub wins!
    try:
        raw_bob = await retrieve_financial_knowledge("FOMO mistake breakout", collection=COLLECTION_USER_MEMORY)
        bob_data = json.loads(raw_bob)
        returned_ids = [r["docId"] for r in bob_data["results"]]
        assert all("user-alice" not in doc_id for doc_id in returned_ids)
        assert "journal:user-bob:j-2" in returned_ids
    finally:
        auth_token_var.reset(tok_auth)
        user_id_var.reset(tok_uid)


def test_prompt_rule_forbids_live_numbers_from_rag():
    prompt = get_system_prompt(enable_portfolio=True)
    assert "retrieve_financial_knowledge" in prompt
    assert "NEVER answer a live price, holding, quantity, or P&L from RAG" in prompt


@pytest.mark.asyncio
async def test_litellm_embeddings_client_calls_endpoint_and_caches(monkeypatch):
    from shared.rag.embeddings import LiteLLMEmbeddingsClient

    calls = {"count": 0}

    class _FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "data": [
                    {"index": 0, "embedding": [0.25, 0.5, 0.75]},
                ]
            }

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json=None, headers=None):
            calls["count"] += 1
            assert url.endswith("/embeddings")
            assert json["model"] == "text-embedding-3-small"
            return _FakeResp()

    monkeypatch.setattr("shared.rag.embeddings.httpx.AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr("shared.rag.embeddings.settings.LITELLM_BASE_URL", "http://litellm:4000/v1")
    monkeypatch.setattr("shared.rag.embeddings.settings.EMBEDDING_MODEL", "text-embedding-3-small")

    client = LiteLLMEmbeddingsClient()
    v1 = await client.embed_query("SEBI margin rules")
    v2 = await client.embed_query("SEBI margin rules")  # cache hit
    assert v1 == [0.25, 0.5, 0.75]
    assert v2 == v1
    assert calls["count"] == 1

