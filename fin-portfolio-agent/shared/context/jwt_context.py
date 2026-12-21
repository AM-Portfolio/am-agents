"""Extract user identity from inbound Bearer JWT (no signature verify — MCP verifies)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)


class JwtVerificationError(Exception):
    """Raised when an inbound confirm JWT fails authentication or authorization."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def bearer_token(auth_header: str) -> str:
    header = (auth_header or "").strip()
    if not header:
        return ""
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return header


def _decode_jwt_payload(token: str) -> dict[str, Any] | None:
    if not token or token.count(".") < 2:
        return None
    try:
        segment = token.split(".")[1]
        padding = "=" * (-len(segment) % 4)
        raw = base64.urlsafe_b64decode(segment + padding)
        payload = json.loads(raw.decode("utf-8"))
        return payload if isinstance(payload, dict) else None
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.debug("jwt_context: could not decode payload: %s", exc)
        return None


def jwt_subject(token: str) -> str | None:
    """Return JWT ``sub`` (or ``userId`` / ``user_id`` fallbacks)."""
    payload = _decode_jwt_payload(token)
    if not payload:
        return None
    for key in ("sub", "userId", "user_id"):
        value = payload.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


def resolve_request_user_id(
    *,
    body_user_id: str | None,
    header_user_id: str | None,
    auth_header: str,
) -> tuple[str, str | None]:
    """
    Pick canonical user id for the request.

    Priority: JWT ``sub`` > non-empty body userId > x-user-id header > anonymous.
    Returns (canonical_user_id, jwt_sub).
    """
    token = bearer_token(auth_header)
    jwt_sub = jwt_subject(token) if token else None

    body = (body_user_id or "").strip()
    header = (header_user_id or "").strip()

    if jwt_sub:
        if body and body not in {"anonymous", "-"} and body != jwt_sub:
            logger.warning(
                "userId mismatch: body=%r jwt_sub=%r — using JWT identity",
                body,
                jwt_sub,
            )
        return jwt_sub, jwt_sub

    if body and body not in {"anonymous", "-"}:
        return body, None
    if header and header not in {"anonymous", "-"}:
        return header, None
    return "anonymous", None


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def verify_confirm_jwt(
    auth_header: str,
    *,
    required_scopes: tuple[str, ...] = ("ai:trade:write",),
    secret: str | None = None,
) -> dict[str, Any]:
    """
    Fail-closed JWT verification for HITL write confirmation.

    Verifies HS256 signature, rejects alg=none, checks `exp`, extracts `sub`,
    and requires at least one scope in `required_scopes`.
    """
    from shared.core.config import settings

    token = bearer_token(auth_header)
    if not token or token.count(".") != 2:
        raise JwtVerificationError(401, "Missing or malformed Bearer token")

    signing_secret = (secret if secret is not None else settings.CONFIRM_JWT_SECRET).strip()
    if not signing_secret:
        raise JwtVerificationError(401, "JWT verification secret is not configured")

    header_b64, payload_b64, sig_b64 = token.split(".")
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise JwtVerificationError(401, f"Malformed JWT encoding: {exc}") from exc

    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise JwtVerificationError(401, "Invalid JWT structure")

    alg = str(header.get("alg") or "").upper()
    if alg != "HS256":
        raise JwtVerificationError(401, f"Unsupported or insecure JWT alg: {alg or 'missing'}")

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = _b64url_encode(
        hmac.new(signing_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    )
    if not hmac.compare_digest(expected_sig, sig_b64):
        raise JwtVerificationError(401, "Invalid JWT signature")

    exp = payload.get("exp")
    if exp is not None:
        try:
            if float(exp) <= time.time():
                raise JwtVerificationError(401, "JWT has expired")
        except (TypeError, ValueError) as exc:
            raise JwtVerificationError(401, "Invalid JWT exp claim") from exc

    sub = str(payload.get("sub") or payload.get("userId") or "").strip()
    if not sub:
        raise JwtVerificationError(401, "JWT missing subject (sub)")

    raw_scope = payload.get("scope") or ""
    if isinstance(raw_scope, list):
        scopes = {str(s).strip() for s in raw_scope if str(s).strip()}
    else:
        scopes = {s for s in str(raw_scope).split() if s}

    if required_scopes and not (scopes & set(required_scopes)):
        raise JwtVerificationError(
            403,
            f"Missing required scope: one of {', '.join(required_scopes)}",
        )

    return {"sub": sub, "scopes": scopes, "claims": payload}
