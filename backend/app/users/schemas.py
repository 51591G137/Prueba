"""Pydantic v2 schemas for authentication and user accounts."""

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import NormalizedEmail, RequiredStr


class LoginRequest(BaseModel):
    """Email + password login payload."""

    model_config = ConfigDict(extra="ignore")

    email: str = ""
    password: str = ""


class ForgotPasswordRequest(BaseModel):
    """Password recovery request payload."""

    model_config = ConfigDict(extra="ignore")

    email: RequiredStr = Field(max_length=254)


class ResetPasswordRequest(BaseModel):
    """Password reset payload."""

    model_config = ConfigDict(extra="ignore")

    token: RequiredStr = Field(max_length=500)
    password: str = Field(min_length=8, max_length=128)


class UserCreate(BaseModel):
    """Staff self-registration payload."""

    model_config = ConfigDict(extra="ignore")

    username: RequiredStr = Field(max_length=80)
    email: NormalizedEmail
    password: str = Field(min_length=8, max_length=128)


class UserUpdate(BaseModel):
    """Staff profile update payload."""

    model_config = ConfigDict(extra="ignore")

    username: RequiredStr | None = Field(default=None, max_length=80)
    email: NormalizedEmail | None = None
    password: str | None = Field(default=None, max_length=128)
    current_password: str | None = Field(default=None, max_length=128)


class UserPublicResponse(BaseModel):
    """Public/directory representation of a user (no email or secrets)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class UserMeResponse(BaseModel):
    """Authenticated user representation including email."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str | None = None


class LoginResponse(BaseModel):
    """Login response with user info and signed Bearer token."""

    user: UserMeResponse
    token: str


class OkMessageResponse(BaseModel):
    """Generic status + message response."""

    ok: bool = True
    message: str | None = None


class DeletedResponse(BaseModel):
    """Standard soft-delete/anonymization response."""

    deleted: bool = True
