"""FastAPI dependency providers for settings, DB sessions, and auth."""

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.errors import AuthenticationError
from app.core.security import verify_access_token
from app.users.models import User

bearer_scheme = HTTPBearer(auto_error=False)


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


def _active_user_by_id(db: Session, user_id: int | None) -> User | None:
    if not user_id:
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        return None
    return user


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
        uid = verify_access_token(credentials.credentials.strip(), secret)
        return _active_user_by_id(db, uid)

    cookie_token = request.cookies.get("session_token")
    if not cookie_token:
        return None
    uid = verify_access_token(cookie_token, secret)
    return _active_user_by_id(db, uid)


def get_current_user(
    user: Annotated[User | None, Depends(get_optional_user)],
) -> User:
    """Require an authenticated, active staff user (HTTP 401 otherwise)."""
    if user is None:
        raise AuthenticationError("No autenticado. Inicia sesión.")
    return user


SettingsDep = Annotated[Settings, Depends(get_settings)]
DbDep = Annotated[Session, Depends(get_db)]
OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]
CurrentUserDep = Annotated[User, Depends(get_current_user)]
