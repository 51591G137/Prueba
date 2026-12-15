"""Authentication and user account endpoints."""

from fastapi import APIRouter, Request, Response, status

from app.core.dependencies import CurrentUserDep, DbDep, OptionalUserDep, SettingsDep
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.queries import get_active
from app.core.security import create_access_token
from app.users import service
from app.users.models import User
from app.users.schemas import (
    DeletedResponse,
    ForgotPasswordRequest,
    LoginRequest,
    LoginResponse,
    OkMessageResponse,
    ResetPasswordRequest,
    UserCreate,
    UserMeResponse,
    UserPublicResponse,
    UserUpdate,
)

router = APIRouter(tags=["auth", "users"])


@router.post("/api/auth/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
) -> LoginResponse:
    """Authenticate by email + password, setting an HttpOnly cookie and returning a Bearer token."""
    user = service.authenticate_user(db, payload.email, payload.password)
    token = create_access_token(user.id, settings.resolved_secret_key())
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        max_age=30 * 86400,
    )
    return LoginResponse(user=UserMeResponse.model_validate(user), token=token)


@router.post("/api/auth/logout", response_model=OkMessageResponse)
def logout(response: Response) -> OkMessageResponse:
    """Clear the web session cookie."""
    response.delete_cookie("session_token")
    return OkMessageResponse(ok=True)


@router.get("/api/auth/me", response_model=UserMeResponse)
def me(user: OptionalUserDep) -> UserMeResponse:
    """Return the currently authenticated user or 401."""
    if user is None:
        raise AuthenticationError("No autenticado.")
    return UserMeResponse.model_validate(user)


@router.post("/api/auth/forgot-password", response_model=OkMessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: DbDep,
    settings: SettingsDep,
) -> OkMessageResponse:
    """Send password recovery link via email without leaking account existence."""
    # shortcut: reset token is sent via email only, never returned in HTTP response (ponytail)
    service.request_password_reset(db, settings, payload.email, str(request.base_url))
    return OkMessageResponse(ok=True, message="Si el correo está registrado, recibirás un enlace.")


@router.post("/api/auth/reset-password", response_model=OkMessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    db: DbDep,
    settings: SettingsDep,
) -> OkMessageResponse:
    """Reset password using a signed recovery token."""
    service.reset_password(db, settings, payload.token, payload.password)
    return OkMessageResponse(ok=True, message="Contraseña actualizada. Ya puedes iniciar sesión.")


@router.get("/api/users", response_model=list[UserPublicResponse])
def list_users(db: DbDep, _current_user: CurrentUserDep) -> list[UserPublicResponse]:
    """List active staff accounts."""
    return [UserPublicResponse.model_validate(u) for u in service.list_users(db)]


@router.post("/api/users", response_model=UserPublicResponse, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: DbDep) -> UserPublicResponse:
    """Register a new staff account."""
    user = service.create_user(db, payload)
    return UserPublicResponse.model_validate(user)


@router.get("/api/users/{user_id}", response_model=UserPublicResponse)
def get_user(user_id: int, db: DbDep, _current_user: CurrentUserDep) -> UserPublicResponse:
    """Fetch an active user by ID."""
    return UserPublicResponse.model_validate(get_active(db, User, user_id))


@router.patch("/api/users/{user_id}", response_model=UserPublicResponse)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> UserPublicResponse:
    """Update the authenticated user's own account."""
    target = get_active(db, User, user_id)
    if target.id != current_user.id:
        raise PermissionDeniedError("Solo puedes editar tu propia cuenta.")
    updated = service.update_user(db, target, payload)
    return UserPublicResponse.model_validate(updated)


@router.delete("/api/users/{user_id}", response_model=DeletedResponse)
def delete_user(
    user_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> DeletedResponse:
    """Anonymize the authenticated user's own account (409 if sole active owner)."""
    target = get_active(db, User, user_id)
    if target.id != current_user.id:
        raise PermissionDeniedError("Solo puedes eliminar tu propia cuenta.")
    service.delete_account(db, target)
    return DeletedResponse()
