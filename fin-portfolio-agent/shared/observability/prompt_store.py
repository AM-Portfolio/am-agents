"""Fetch a managed prompt from Langfuse with a short cache and a safe local fallback."""
from __future__ import annotations

import base64
import logging
import time
from urllib.parse import quote

import httpx

from shared.core.config import settings

logger = logging.getLogger(__name__)

_CACHE_TTL_S = 300.0
_cache: dict[str, tuple[float, str]] = {}


def _auth() -> str | None:
    pk, sk = settings.LANGFUSE_PUBLIC_KEY, settings.LANGFUSE_SECRET_KEY
    return base64.b64encode(f"{pk}:{sk}".encode()).decode() if pk and sk else None


def clear_cache() -> None:
    _cache.clear()


async def fetch_prompt_text(name: str, fallback: str) -> str:
    """Langfuse text for `name` (label from LANGFUSE_PROMPT_LABEL); `fallback` on any failure.

    Never raises: a Langfuse outage must not break a chat turn.
    """
    if not settings.LANGFUSE_ENABLED:
        return fallback
    now = time.monotonic()
    hit = _cache.get(name)
    if hit and now - hit[0] < _CACHE_TTL_S:
        return hit[1]

    text = fallback
    auth, host = _auth(), (settings.LANGFUSE_HOST or "").rstrip("/")
    if auth and host:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    f"{host}/api/public/v2/prompts/{quote(name, safe='')}",
                    params={"label": settings.LANGFUSE_PROMPT_LABEL or "production"},
                    headers={"Authorization": f"Basic {auth}"},
                )
            if resp.status_code == 200 and isinstance(resp.json().get("prompt"), str):
                text = resp.json()["prompt"]
            elif resp.status_code != 404:
                logger.warning("Prompt %s fetch -> %s", name, resp.status_code)
        except Exception as exc:
            logger.warning("Prompt %s fetch failed (%s) — using built-in", name, exc)
    _cache[name] = (now, text)
    return text
