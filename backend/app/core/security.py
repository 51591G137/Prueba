"""Stdlib password hashing (scrypt) and signed token helpers."""

import hashlib
import hmac
import secrets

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


def _serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key)


def create_access_token(user_id: int, secret_key: str) -> str:
    """Create a signed Bearer access token (valid 30 days)."""
    return str(_serializer(secret_key).dumps({"user_id": user_id}, salt="access-token"))


def verify_access_token(token: str, secret_key: str, max_age: int = 30 * 86400) -> int | None:
    """Validate an access token and return user_id, or None if invalid/expired."""
    try:
        data = _serializer(secret_key).loads(token, salt="access-token", max_age=max_age)
        uid = data.get("user_id")
        return uid if isinstance(uid, int) else None
    except (BadSignature, SignatureExpired):
        return None


def create_reset_token(user_id: int, secret_key: str) -> str:
    """Create a signed password-reset token (valid 1 hour)."""
    return str(_serializer(secret_key).dumps({"user_id": user_id}, salt="password-reset"))


def verify_reset_token(token: str, secret_key: str, max_age: int = 3600) -> int | None:
    """Validate a password-reset token and return user_id, or None if invalid/expired."""
    try:
        data = _serializer(secret_key).loads(token, salt="password-reset", max_age=max_age)
        uid = data.get("user_id")
        return uid if isinstance(uid, int) else None
    except (BadSignature, SignatureExpired):
        return None
