"""Cryptographic primitives: Argon2id passwords, JWT tokens, opaque token hashing, OTP HMAC."""

from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import secrets
from typing import Any
import uuid

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
import jwt

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=1,
)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Check whether stored Argon2id parameters should be upgraded."""
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of an opaque token for safe DB storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: uuid.UUID,
    roles: list[str],
    active_role: str,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed JWT access token and return (token, expires_in_seconds)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + delta

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "roles": roles,
        "active_role": active_role,
        "type": "access",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return token, int(delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    """Validate and decode a signed JWT access token."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
        )
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired access token.") from exc

    if payload.get("type") != "access" or not payload.get("sub"):
        raise AuthenticationError("Malformed access token claims.")
    return payload


def generate_numeric_otp(digits: int = 6) -> str:
    """Generate a zero-padded cryptographically random numeric OTP."""
    upper = 10**digits
    return f"{secrets.randbelow(upper):0{digits}d}"


def compute_otp_hmac(otp: str, context_id: str) -> str:
    """Compute keyed HMAC-SHA256 for backend-only OTP verification."""
    settings = get_settings()
    msg = f"{context_id}:{otp}".encode("utf-8")
    return hmac.new(
        settings.otp_hmac_secret.encode("utf-8"),
        msg,
        hashlib.sha256,
    ).hexdigest()


def verify_otp_hmac(otp: str, context_id: str, expected_hash: str) -> bool:
    """Constant-time verification of a submitted OTP."""
    candidate = compute_otp_hmac(otp, context_id)
    return hmac.compare_digest(candidate, expected_hash)


def _pod_fernet() -> Fernet:
    settings = get_settings()
    digest = hashlib.sha256(
        f"medibridge-pod:{settings.otp_hmac_secret}".encode("utf-8")
    ).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_pod_otp(otp: str) -> str:
    """Encrypt an active POD OTP so only authorized customer/admin endpoints can display it."""
    return _pod_fernet().encrypt(otp.encode("utf-8")).decode("utf-8")


def decrypt_pod_otp(token: str) -> str | None:
    """Decrypt an active POD OTP for authorized display."""
    try:
        return _pod_fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None
