"""FastAPI dependency providers for settings, DB sessions, auth, CSRF, and manage tokens."""

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, Header, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.security import password_fingerprint, verify_access_token
from app.users.models import User

bearer_scheme = HTTPBearer(auto_error=False)
MUTATING_METHODS = {"POST", "PATCH", "PUT", "DELETE"}


def get_settings(request: Request) -> Settings:
    """Retrieve application Settings stored on app.state."""
    settings: Settings = request.app.state.settings
    return settings


def get_db(request: Request) -> Generator[Session]:
    """Yield a scoped SQLAlchemy Session per request."""
    session_factory: sessionmaker[Session] = request.app.state.session_factory
    db = session_factory()
    try:
        yield db
    finally:
        db.close()


def _active_user_from_claims(db: Session, claims: tuple[int, int, str] | None) -> User | None:
    if claims is None:
        return None
    user_id, tv, pfp = claims
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        return None
    if user.token_version != tv or password_fingerprint(user.hashed_password) != pfp:
        return None
    return user


def _enforce_cookie_csrf(request: Request, settings: Settings) -> None:
    if request.method not in MUTATING_METHODS:
        return
    origin = request.headers.get("Origin")
    sec_fetch_site = request.headers.get("Sec-Fetch-Site")
    allowed = set(settings.cors_origins)
    if sec_fetch_site == "cross-site" and origin not in allowed:
        raise PermissionDeniedError("Petición bloqueada por protección CSRF.")
    if origin is not None and origin not in allowed:
        raise PermissionDeniedError("Origen no permitido para sesión por cookie (CSRF).")


def get_optional_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User | None:
    """Resolve authenticated staff user from Bearer token or session_token cookie, or None."""
    secret = settings.resolved_secret_key()
    auth_header = request.headers.get("Authorization")
    if auth_header is not None:
        if credentials is None or credentials.scheme.lower() != "bearer":
            return None
        claims = verify_access_token(credentials.credentials.strip(), secret)
        return _active_user_from_claims(db, claims)

    cookie_token = request.cookies.get("session_token")
    if not cookie_token:
        return None
    claims = verify_access_token(cookie_token, secret)
    user = _active_user_from_claims(db, claims)
    if user is not None:
        _enforce_cookie_csrf(request, settings)
    return user


def get_current_user(
    user: Annotated[User | None, Depends(get_optional_user)],
) -> User:
    """Require an authenticated, active staff user (HTTP 401 otherwise)."""
    if user is None:
        raise AuthenticationError("No autenticado. Inicia sesión.")
    return user


def get_manage_token(
    x_manage_token: Annotated[str | None, Header(alias="X-Manage-Token")] = None,
    manage_token: Annotated[str | None, Query()] = None,
) -> str | None:
    """Extract optional diner capability token from X-Manage-Token header or query param."""
    raw = x_manage_token or manage_token
    return raw.strip() if raw and raw.strip() else None


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbDep = Annotated[Session, Depends(get_db)]
OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]
CurrentUserDep = Annotated[User, Depends(get_current_user)]
ManageTokenDep = Annotated[str | None, Depends(get_manage_token)]
