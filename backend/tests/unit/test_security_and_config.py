"""Unit tests for cryptographic helpers, Neon URL normalization, and rate limiting."""

import uuid

import pytest

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, RateLimitError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import (
    compute_otp_hmac,
    create_access_token,
    decode_access_token,
    generate_numeric_otp,
    hash_password,
    hash_token,
    verify_otp_hmac,
    verify_password,
)


def test_argon2_password_hashing_and_verification() -> None:
    digest = hash_password("MediBridge#2026")
    assert digest.startswith("$argon2id$")
    assert verify_password("MediBridge#2026", digest) is True
    assert verify_password("WrongPassword1", digest) is False


def test_jwt_access_token_roundtrip_and_tamper_rejection() -> None:
    uid = uuid.uuid4()
    token, expires_in = create_access_token(
        user_id=uid,
        roles=["CUSTOMER"],
        active_role="CUSTOMER",
    )
    assert expires_in > 0
    payload = decode_access_token(token)
    assert payload["sub"] == str(uid)
    assert payload["roles"] == ["CUSTOMER"]

    tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")
    with pytest.raises(AuthenticationError):
        decode_access_token(tampered)


def test_neon_database_url_normalization() -> None:
    cfg = Settings(
        database_url=(
            "postgresql://neondb_owner:secret@ep-cool-leaf-123.ap-southeast-1.aws.neon.tech/"
            "medibridge?sslmode=require&channel_binding=require"
        )
    )
    async_url, connect_args = cfg.build_async_engine_config()
    assert async_url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in async_url
    assert "channel_binding" not in async_url
    assert connect_args == {"ssl": "require"}
    assert cfg.sync_database_url.startswith("postgresql+psycopg2://")


def test_otp_hmac_verification() -> None:
    otp = generate_numeric_otp(6)
    assert len(otp) == 6 and otp.isdigit()
    ctx = str(uuid.uuid4())
    digest = compute_otp_hmac(otp, ctx)
    assert verify_otp_hmac(otp, ctx, digest) is True
    assert verify_otp_hmac("000000" if otp != "000000" else "999999", ctx, digest) is False
    assert hash_token("abc") != "abc"


def test_sliding_window_rate_limiter() -> None:
    now = 100.0
    limiter = SlidingWindowRateLimiter(clock=lambda: now)
    limiter.check("login:127.0.0.1", max_requests=2, window_seconds=60)
    limiter.check("login:127.0.0.1", max_requests=2, window_seconds=60)
    with pytest.raises(RateLimitError):
        limiter.check("login:127.0.0.1", max_requests=2, window_seconds=60)

    now = 161.0
    limiter.check("login:127.0.0.1", max_requests=2, window_seconds=60)
