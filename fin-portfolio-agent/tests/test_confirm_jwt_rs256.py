"""RS256 (Keycloak JWKS) verification for the HITL confirm endpoint."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from shared.context import jwt_context
from shared.context.jwt_context import JwtVerificationError, verify_confirm_jwt
from shared.core.config import settings

ISSUER = "http://auth.example.test/auth/realms/am-dev-realm"
KID = "kid-1"
HS_SECRET = "test-confirm-signing-secret-32b"


def _new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


PRIVATE_KEY = _new_key()
OTHER_KEY = _new_key()


def _public_jwk(private_key, kid: str = KID) -> dict:
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return jwk


def _rs_token(
    *,
    sub: str | None = "user-a",
    iss: str = ISSUER,
    scope: str = "openid profile email",
    exp_offset: int = 300,
    kid: str = KID,
    key=PRIVATE_KEY,
    extra: dict | None = None,
) -> str:
    claims: dict = {"iss": iss, "scope": scope, "exp": int(time.time()) + exp_offset}
    if sub is not None:
        claims["sub"] = sub
    claims.update(extra or {})
    return pyjwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


@pytest.fixture
def jwks(monkeypatch):
    """Monkeypatched JWKS fetch; returns a dict with call counter and served keys."""
    state = {"calls": 0, "keys": [_public_jwk(PRIVATE_KEY)]}

    def fake_fetch(issuer: str):
        state["calls"] += 1
        assert issuer == ISSUER
        return list(state["keys"])

    jwt_context._JWKS_CACHE.clear()
    monkeypatch.setattr(jwt_context, "_fetch_jwks", fake_fetch)
    monkeypatch.setattr(settings, "CONFIRM_JWT_ALLOWED_ISSUERS", [ISSUER])
    monkeypatch.setattr(settings, "CONFIRM_REQUIRE_AI_SCOPES", False)
    monkeypatch.setattr(settings, "CONFIRM_JWKS_CACHE_SECONDS", 3600)
    yield state
    jwt_context._JWKS_CACHE.clear()


def _bearer(token: str) -> str:
    return f"Bearer {token}"


def test_valid_rs256_token_accepted(jwks):
    out = verify_confirm_jwt(_bearer(_rs_token()), required_scopes=("ai:trade:write",))
    assert out["sub"] == "user-a"
    assert jwks["calls"] == 1
    # Cached on second call.
    verify_confirm_jwt(_bearer(_rs_token()), required_scopes=("ai:trade:write",))
    assert jwks["calls"] == 1


def test_wrong_issuer_rejected(jwks):
    with pytest.raises(JwtVerificationError) as exc:
        verify_confirm_jwt(_bearer(_rs_token(iss="http://evil.test/realms/x")))
    assert exc.value.status_code == 401
    assert jwks["calls"] == 0


def test_empty_allowed_issuers_fails_closed(jwks, monkeypatch):
    monkeypatch.setattr(settings, "CONFIRM_JWT_ALLOWED_ISSUERS", [])
    with pytest.raises(JwtVerificationError) as exc:
        verify_confirm_jwt(_bearer(_rs_token()))
    assert exc.value.status_code == 401


def test_expired_rejected(jwks):
    with pytest.raises(JwtVerificationError) as exc:
        verify_confirm_jwt(_bearer(_rs_token(exp_offset=-600)))
    assert exc.value.status_code == 401
    assert "expired" in exc.value.detail


def test_bad_signature_rejected(jwks):
    with pytest.raises(JwtVerificationError) as exc:
        verify_confirm_jwt(_bearer(_rs_token(key=OTHER_KEY)))
    assert exc.value.status_code == 401


def test_missing_sub_rejected(jwks):
    with pytest.raises(JwtVerificationError) as exc:
        verify_confirm_jwt(_bearer(_rs_token(sub=None)))
    assert exc.value.status_code == 401


def test_unknown_kid_triggers_single_refetch(jwks):
    # Prime cache with the old key set.
    verify_confirm_jwt(_bearer(_rs_token()))
    assert jwks["calls"] == 1

    # Key rotation: new kid appears only after refetch.
    jwks["keys"] = [_public_jwk(PRIVATE_KEY), _public_jwk(OTHER_KEY, kid="kid-2")]
    out = verify_confirm_jwt(_bearer(_rs_token(kid="kid-2", key=OTHER_KEY)))
    assert out["sub"] == "user-a"
    assert jwks["calls"] == 2

    # Still-unknown kid: exactly one refetch, then reject.
    with pytest.raises(JwtVerificationError) as exc:
        verify_confirm_jwt(_bearer(_rs_token(kid="kid-missing")))
    assert exc.value.status_code == 401
    assert jwks["calls"] == 3


def test_scope_required_when_flag_true(jwks, monkeypatch):
    monkeypatch.setattr(settings, "CONFIRM_REQUIRE_AI_SCOPES", True)
    with pytest.raises(JwtVerificationError) as exc:
        verify_confirm_jwt(_bearer(_rs_token()), required_scopes=("ai:trade:write",))
    assert exc.value.status_code == 403


def test_scope_satisfied_by_keycloak_role_when_flag_true(jwks, monkeypatch):
    monkeypatch.setattr(settings, "CONFIRM_REQUIRE_AI_SCOPES", True)
    token = _rs_token(extra={"resource_access": {"am-ui": {"roles": ["ai:trade:write"]}}})
    out = verify_confirm_jwt(_bearer(token), required_scopes=("ai:trade:write",))
    assert out["sub"] == "user-a"
    token = _rs_token(extra={"realm_access": {"roles": ["ai:write"]}})
    assert verify_confirm_jwt(_bearer(token), required_scopes=("ai:write",))["sub"] == "user-a"


def test_accepted_without_ai_scopes_when_flag_false(jwks):
    out = verify_confirm_jwt(_bearer(_rs_token(scope="openid")), required_scopes=("ai:trade:write",))
    assert out["sub"] == "user-a"


def test_hs256_path_still_works(jwks, monkeypatch):
    monkeypatch.setattr(settings, "CONFIRM_JWT_SECRET", HS_SECRET)

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")

    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64(
        json.dumps({"sub": "user-h", "scope": "ai:trade:write", "exp": int(time.time()) + 300}).encode()
    )
    sig = b64(hmac.new(HS_SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    out = verify_confirm_jwt(_bearer(f"{header}.{payload}.{sig}"))
    assert out["sub"] == "user-h"
    assert jwks["calls"] == 0
