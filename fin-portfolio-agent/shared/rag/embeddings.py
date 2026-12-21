"""Remote embeddings client via LiteLLM /embeddings (keeps prod Docker slim)."""
from __future__ import annotations

import logging
from collections import OrderedDict
from typing import Sequence

import httpx

from shared.core.config import settings

logger = logging.getLogger(__name__)


class LiteLLMEmbeddingsClient:
    """Calls LiteLLM OpenAI-compatible /embeddings endpoint with an LRU cache."""

    def __init__(self, *, max_cache: int = 256, timeout: float = 15.0) -> None:
        self._cache: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
        self._max_cache = max_cache
        self._timeout = timeout

    def _endpoint(self) -> tuple[str, str]:
        base = (settings.LITELLM_BASE_URL or settings.LLM_PLAN_A_BASE_URL or "").rstrip("/")
        key = (settings.LITELLM_MASTER_KEY or settings.LLM_PLAN_A_API_KEY or "").strip()
        return f"{base}/embeddings", key

    async def embed_texts(
        self,
        texts: Sequence[str],
        *,
        model: str | None = None,
    ) -> list[list[float]]:
        if not texts:
            return []
        embed_model = (model or settings.EMBEDDING_MODEL or "text-embedding-3-small").strip()

        results: list[list[float] | None] = [None] * len(texts)
        missing_indices: list[int] = []
        missing_texts: list[str] = []

        for idx, text in enumerate(texts):
            cache_key = (embed_model, text)
            if cache_key in self._cache:
                self._cache.move_to_end(cache_key)
                results[idx] = self._cache[cache_key]
            else:
                missing_indices.append(idx)
                missing_texts.append(text)

        if missing_texts:
            url, api_key = self._endpoint()
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            payload = {"model": embed_model, "input": missing_texts}
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                body = resp.json()

            data_items = sorted(body.get("data") or [], key=lambda d: int(d.get("index", 0)))
            for idx, item in zip(missing_indices, data_items):
                vec = [float(x) for x in item["embedding"]]
                results[idx] = vec
                cache_key = (embed_model, texts[idx])
                self._cache[cache_key] = vec
                self._cache.move_to_end(cache_key)
                while len(self._cache) > self._max_cache:
                    self._cache.popitem(last=False)

        return [v if v is not None else [] for v in results]

    async def embed_query(self, query: str, *, model: str | None = None) -> list[float]:
        vectors = await self.embed_texts([query], model=model)
        return vectors[0] if vectors else []

    def clear_cache(self) -> None:
        self._cache.clear()


embeddings_client = LiteLLMEmbeddingsClient()
