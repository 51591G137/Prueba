"""Pydantic v2 schemas for roles, team members, and invitations."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.utils import NormalizedEmail, RequiredStr


class MyAccessResponse(BaseModel):
    """Authenticated user's role and privileges in a restaurant."""

    restaurant_id: int
    role_id: int
    role_code: str | None
    role_name: str
    all_privileges: bool = False
    kitchen_only: bool = False
    privileges: list[str]


class RoleResponse(BaseModel):
    """Role summary with granted privilege codes."""

    id: int
    restaurant_id: int | None
    code: str | None
    name: str
    description: str | None
    all_privileges: bool
    kitchen_only: bool = False
    grantable: bool = False
    privileges: list[str]


class MemberResponse(BaseModel):
    """Active restaurant staff member."""

    user_id: int
    username: str
    role_id: int
    role_code: str | None
    role_name: str
    assigned_at: str | None
    assigned_by: str | None = None
    is_you: bool = False
    editable: bool = False


class MemberRoleUpdate(BaseModel):
    """Payload to change a staff member's role."""

    model_config = ConfigDict(extra="ignore")

    role_code: RequiredStr = Field(max_length=30)


class InvitationCreate(BaseModel):
    """Payload to invite a staff member by email and role."""

    model_config = ConfigDict(extra="ignore")

    email: NormalizedEmail
    role_code: RequiredStr = Field(max_length=30)


class InvitationAccept(BaseModel):
    """Payload to accept a restaurant invitation using its raw token."""

    model_config = ConfigDict(extra="ignore")

    token: RequiredStr = Field(max_length=200)


class InvitationDecline(BaseModel):
    """Payload to decline a restaurant invitation using its raw token."""

    model_config = ConfigDict(extra="ignore")

    token: RequiredStr = Field(max_length=200)


class InvitationResponse(BaseModel):
    """Invitation metadata (never exposes token or token_hash)."""

    id: int
    restaurant_id: int
    role_id: int
    role_code: str | None
    role_name: str
    email: str
    status: Literal["pendiente", "aceptada", "rechazada", "revocada", "caducada"]
    created_at: str | None
    expires_at: str | None
    responded_at: str | None


class UserInvitationResponse(InvitationResponse):
    """Invitation metadata enriched with restaurant and inviter display names."""

    restaurant_name: str | None = None
    invited_by: str | None = None
