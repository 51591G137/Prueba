"""Authentication and user account endpoints."""

from fastapi import APIRouter, Depends, Response, status

from app.core.dependencies import CurrentUserDep, DbDep, OptionalUserDep, SettingsDep
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.queries import get_active
from app.core.ratelimit import rate_limit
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


@router.post(
    "/api/auth/login",
    response_model=LoginResponse,
    dependencies=[Depends(rate_limit("auth_login", 10, 60))],
)
def login(
    payload: LoginRequest,
    response: Response,
    db: DbDep,
    settings: SettingsDep,
) -> LoginResponse:
    """Authenticate by email + password, setting an HttpOnly cookie and returning a Bearer token."""
    user = service.authenticate_user(db, payload.email, payload.password)
    token = create_access_token(
        user.id,
        settings.resolved_secret_key(),
        token_version=user.token_version,
        hashed_password=user.hashed_password,
    )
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


@router.post("/api/auth/logout-all", response_model=OkMessageResponse)
def logout_all(
    response: Response,
    db: DbDep,
    current_user: CurrentUserDep,
) -> OkMessageResponse:
    """Revoke all active Bearer and cookie sessions for the authenticated user."""
    service.revoke_all_sessions(db, current_user)
    response.delete_cookie("session_token")
    return OkMessageResponse(ok=True, message="Sesiones cerradas en todos los dispositivos.")


@router.get("/api/auth/me", response_model=UserMeResponse)
def me(user: OptionalUserDep) -> UserMeResponse:
    """Return the currently authenticated user or 401."""
    if user is None:
        raise AuthenticationError("No autenticado.")
    return UserMeResponse.model_validate(user)


@router.post(
    "/api/auth/forgot-password",
    response_model=OkMessageResponse,
    dependencies=[Depends(rate_limit("auth_forgot", 5, 300))],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: DbDep,
    settings: SettingsDep,
) -> OkMessageResponse:
    """Send password recovery link via email without leaking account existence."""
    # shortcut: reset token is sent via email only, never returned in HTTP response (ponytail)
    service.request_password_reset(db, settings, payload.email)
    return OkMessageResponse(ok=True, message="Si el correo está registrado, recibirás un enlace.")


@router.post(
    "/api/auth/reset-password",
    response_model=OkMessageResponse,
    dependencies=[Depends(rate_limit("auth_reset", 5, 300))],
)
def reset_password(
    payload: ResetPasswordRequest,
    db: DbDep,
    settings: SettingsDep,
) -> OkMessageResponse:
    """Reset password using a signed single-use recovery token."""
    service.reset_password(db, settings, payload.token, payload.password)
    return OkMessageResponse(ok=True, message="Contraseña actualizada. Ya puedes iniciar sesión.")


@router.get("/api/users", response_model=list[UserPublicResponse])
def list_users(db: DbDep, current_user: CurrentUserDep) -> list[UserPublicResponse]:
    """List active staff accounts sharing a restaurant with the authenticated user."""
    return [UserPublicResponse.model_validate(u) for u in service.list_coworkers(db, current_user.id)]


@router.post(
    "/api/users",
    response_model=UserPublicResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", 10, 60))],
)
def create_user(payload: UserCreate, db: DbDep) -> UserPublicResponse:
    """Register a new staff account."""
    user = service.create_user(db, payload)
    return UserPublicResponse.model_validate(user)


@router.get("/api/users/{user_id}", response_model=UserPublicResponse)
def get_user(user_id: int, db: DbDep, current_user: CurrentUserDep) -> UserPublicResponse:
    """Fetch an active user by ID (scoped to self or active restaurant co-workers)."""
    target = get_active(db, User, user_id)
    if not service.shares_active_restaurant(db, current_user.id, target.id):
        raise PermissionDeniedError("No tienes permiso para ver este usuario.")
    return UserPublicResponse.model_validate(target)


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
