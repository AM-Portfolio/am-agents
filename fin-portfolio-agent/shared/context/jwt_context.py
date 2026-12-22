"""Extract user identity from inbound Bearer JWT (no signature verify — MCP verifies)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import threading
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

    header_b64, payload_b64, sig_b64 = token.split(".")
    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise JwtVerificationError(401, f"Malformed JWT encoding: {exc}") from exc

    if not isinstance(header, dict) or not isinstance(payload, dict):
        raise JwtVerificationError(401, "Invalid JWT structure")

    alg = str(header.get("alg") or "").upper()
    if alg == "RS256":
        # Keycloak access token: verified against the issuer's JWKS (see _verify_rs256).
        return _verify_rs256(token, header, payload, required_scopes=required_scopes)
    if alg != "HS256":
        raise JwtVerificationError(401, f"Unsupported or insecure JWT alg: {alg or 'missing'}")

    signing_secret = (secret if secret is not None else settings.CONFIRM_JWT_SECRET).strip()
    if not signing_secret:
        raise JwtVerificationError(401, "JWT verification secret is not configured")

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


# ---------------------------------------------------------------------------
# RS256 (Keycloak) verification via issuer JWKS
# ---------------------------------------------------------------------------

_JWKS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_JWKS_LOCK = threading.Lock()
_RS256_LEEWAY_SECONDS = 30


def _fetch_jwks(issuer: str) -> list[dict[str, Any]]:
    """Fetch the JWKS key list for a Keycloak issuer (realm URL)."""
    import httpx

    url = issuer.rstrip("/") + "/protocol/openid-connect/certs"
    resp = httpx.get(url, timeout=5.0)
    resp.raise_for_status()
    data = resp.json()
    keys = data.get("keys") if isinstance(data, dict) else None
    if not isinstance(keys, list):
        raise ValueError("JWKS response has no 'keys' list")
    return [k for k in keys if isinstance(k, dict)]


def _get_jwks(issuer: str, *, force: bool = False) -> list[dict[str, Any]]:
    from shared.core.config import settings

    ttl = max(int(settings.CONFIRM_JWKS_CACHE_SECONDS), 0)
    now = time.time()
    with _JWKS_LOCK:
        cached = _JWKS_CACHE.get(issuer)
        if cached and not force and now - cached[0] < ttl:
            return cached[1]
    try:
        keys = _fetch_jwks(issuer)
    except Exception as exc:
        raise JwtVerificationError(401, f"Unable to fetch JWKS for issuer: {exc}") from exc
    with _JWKS_LOCK:
        _JWKS_CACHE[issuer] = (now, keys)
    return keys


def _find_jwk(keys: list[dict[str, Any]], kid: str) -> dict[str, Any] | None:
    for key in keys:
        if key.get("kid") == kid and key.get("kty") == "RSA" and key.get("use", "sig") == "sig":
            return key
    return None


def _token_scopes_and_roles(payload: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    raw_scope = payload.get("scope") or ""
    if isinstance(raw_scope, list):
        names |= {str(s).strip() for s in raw_scope if str(s).strip()}
    else:
        names |= {s for s in str(raw_scope).split() if s}
    realm = payload.get("realm_access")
    if isinstance(realm, dict) and isinstance(realm.get("roles"), list):
        names |= {str(r) for r in realm["roles"]}
    resources = payload.get("resource_access")
    if isinstance(resources, dict):
        for entry in resources.values():
            if isinstance(entry, dict) and isinstance(entry.get("roles"), list):
                names |= {str(r) for r in entry["roles"]}
    return names


def _verify_rs256(
    token: str,
    header: dict[str, Any],
    unverified_payload: dict[str, Any],
    *,
    required_scopes: tuple[str, ...],
) -> dict[str, Any]:
    """Verify a Keycloak RS256 access token against its (allow-listed) issuer JWKS."""
    from shared.core.config import settings

    try:
        import jwt as pyjwt
        from jwt.algorithms import RSAAlgorithm
    except ImportError as exc:  # pragma: no cover - dependency is pinned
        raise JwtVerificationError(401, "RS256 verification unavailable (PyJWT missing)") from exc

    allowed = {i.strip().rstrip("/") for i in settings.CONFIRM_JWT_ALLOWED_ISSUERS if i.strip()}
    if not allowed:
        raise JwtVerificationError(401, "No trusted JWT issuers configured for RS256")

    issuer = str(unverified_payload.get("iss") or "").strip().rstrip("/")
    if not issuer or issuer not in allowed:
        raise JwtVerificationError(401, "JWT issuer is not trusted")

    kid = str(header.get("kid") or "").strip()
    if not kid:
        raise JwtVerificationError(401, "JWT missing key id (kid)")

    jwk = _find_jwk(_get_jwks(issuer), kid)
    if jwk is None:
        # Key rotation: refetch once on unknown kid.
        jwk = _find_jwk(_get_jwks(issuer, force=True), kid)
    if jwk is None:
        raise JwtVerificationError(401, "JWT signing key not found in issuer JWKS")

    try:
        public_key = RSAAlgorithm.from_jwk(json.dumps(jwk))
        claims = pyjwt.decode(
            token,
            key=public_key,
            algorithms=["RS256"],
            issuer=str(unverified_payload.get("iss")),
            leeway=_RS256_LEEWAY_SECONDS,
            options={"require": ["exp", "sub"], "verify_aud": False},
        )
    except pyjwt.ExpiredSignatureError as exc:
        raise JwtVerificationError(401, "JWT has expired") from exc
    except pyjwt.InvalidSignatureError as exc:
        raise JwtVerificationError(401, "Invalid JWT signature") from exc
    except pyjwt.MissingRequiredClaimError as exc:
        if exc.claim == "sub":
            raise JwtVerificationError(401, "JWT missing subject (sub)") from exc
        raise JwtVerificationError(401, f"JWT missing required claim: {exc.claim}") from exc
    except pyjwt.PyJWTError as exc:
        raise JwtVerificationError(401, f"Invalid JWT: {exc}") from exc
    except Exception as exc:
        raise JwtVerificationError(401, f"JWT verification failed: {exc}") from exc

    sub = str(claims.get("sub") or "").strip()
    if not sub:
        raise JwtVerificationError(401, "JWT missing subject (sub)")

    scopes = _token_scopes_and_roles(claims)
    if settings.CONFIRM_REQUIRE_AI_SCOPES and required_scopes and not (
        scopes & set(required_scopes)
    ):
        raise JwtVerificationError(
            403,
            f"Missing required scope: one of {', '.join(required_scopes)}",
        )

    return {"sub": sub, "scopes": scopes, "claims": claims}
