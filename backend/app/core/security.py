"""Stdlib password hashing (scrypt), token fingerprinting, and signed token helpers."""

import hashlib
import hmac
import secrets
from typing import Literal

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_MAXMEM = 64 * 1024 * 1024


def hash_password(password: str) -> str:
    """Hash a password using stdlib hashlib.scrypt with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=64,
        maxmem=SCRYPT_MAXMEM,
    ).hex()
    return f"scrypt:{SCRYPT_N}:{SCRYPT_R}:{SCRYPT_P}${salt}${digest}"


def verify_password(stored_hash: str, password: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash."""
    if not stored_hash or not password or "$" not in stored_hash:
        return False
    try:
        method, salt, expected_hex = stored_hash.split("$", 2)
        parts = method.split(":")
        if len(parts) != 4 or parts[0] != "scrypt":
            return False
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt.encode("utf-8"),
            n=n,
            r=r,
            p=p,
            dklen=len(bytes.fromhex(expected_hex)),
            maxmem=SCRYPT_MAXMEM,
        ).hex()
        return hmac.compare_digest(derived, expected_hex)
    except (ValueError, TypeError):
        return False


def password_fingerprint(hashed_password: str | None) -> str:
    """Return a short SHA-256 fingerprint of the password hash for single-use token invalidation."""
    return hashlib.sha256((hashed_password or "").encode("utf-8")).hexdigest()[:16]


def _serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key)


def create_access_token(
    user_id: int,
    secret_key: str,
    *,
    token_version: int = 0,
    hashed_password: str | None = None,
) -> str:
    """Create a signed Bearer access token bound to token_version and password fingerprint."""
    payload = {
        "user_id": user_id,
        "tv": token_version,
        "pfp": password_fingerprint(hashed_password),
    }
    return str(_serializer(secret_key).dumps(payload, salt="access-token"))


def verify_access_token(
    token: str,
    secret_key: str,
    max_age: int = 30 * 86400,
) -> tuple[int, int, str] | None:
    """Validate an access token and return (user_id, token_version, password_fingerprint) or None."""
    try:
        data = _serializer(secret_key).loads(token, salt="access-token", max_age=max_age)
        uid = data.get("user_id")
        tv = data.get("tv")
        pfp = data.get("pfp")
        if isinstance(uid, int) and isinstance(tv, int) and isinstance(pfp, str):
            return uid, tv, pfp
        return None
    except (BadSignature, SignatureExpired):
        return None


def create_reset_token(
    user_id: int,
    secret_key: str,
    *,
    token_version: int = 0,
    hashed_password: str | None = None,
) -> str:
    """Create a single-use signed password-reset token (valid 1 hour)."""
    payload = {
        "user_id": user_id,
        "tv": token_version,
        "pfp": password_fingerprint(hashed_password),
    }
    return str(_serializer(secret_key).dumps(payload, salt="password-reset"))


def verify_reset_token(
    token: str,
    secret_key: str,
    max_age: int = 3600,
) -> tuple[int, int, str] | None:
    """Validate a password-reset token and return (user_id, token_version, password_fingerprint) or None."""
    try:
        data = _serializer(secret_key).loads(token, salt="password-reset", max_age=max_age)
        uid = data.get("user_id")
        tv = data.get("tv")
        pfp = data.get("pfp")
        if isinstance(uid, int) and isinstance(tv, int) and isinstance(pfp, str):
            return uid, tv, pfp
        return None
    except (BadSignature, SignatureExpired):
        return None


def create_manage_token(
    scope: Literal["customer", "reservation"],
    resource_id: int,
    secret_key: str,
) -> str:
    """Create a signed capability token for anonymous diner self-service management."""
    return str(_serializer(secret_key).dumps({"id": resource_id}, salt=f"manage-{scope}"))


def verify_manage_token(
    token: str,
    scope: Literal["customer", "reservation"],
    secret_key: str,
    max_age: int = 90 * 86400,
) -> int | None:
    """Validate a diner manage_token and return resource_id, or None."""
    if not token:
        return None
    try:
        data = _serializer(secret_key).loads(token.strip(), salt=f"manage-{scope}", max_age=max_age)
        rid = data.get("id")
        return rid if isinstance(rid, int) else None
    except (BadSignature, SignatureExpired):
        return None


def generate_invitation_token() -> str:
    """Generate a high-entropy URL-safe invitation token."""
    return secrets.token_urlsafe(32)


def hash_invitation_token(token: str) -> str:
    """Return the SHA-256 hex digest stored in invitations.token_hash."""
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()
