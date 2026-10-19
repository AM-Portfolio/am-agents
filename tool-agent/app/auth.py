"""Inbound API-key gate for tool-agent public HTTP (/tools).

When TOOL_AGENT_API_KEY is set, require matching X-Tool-Api-Key or Bearer.
When unset, requests are allowed (local/dev until Vault seeds the key).
"""

from __future__ import annotations

import secrets
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config import settings

PUBLIC_PREFIXES = ("/health", "/ready", "/docs", "/redoc", "/openapi.json")


def _extract_key(request: Request) -> str | None:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return (request.headers.get("x-tool-api-key") or "").strip() or None


class ApiKeyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        expected = (settings.TOOL_AGENT_API_KEY or "").strip()
        if not expected:
            return await call_next(request)

        path = request.url.path or ""
        if any(path == p or path.startswith(p + "/") for p in PUBLIC_PREFIXES):
            return await call_next(request)

        raw = _extract_key(request)
        if not raw or not secrets.compare_digest(raw, expected):
            return JSONResponse({"detail": "Tool-agent API key required"}, status_code=401)
        return await call_next(request)
