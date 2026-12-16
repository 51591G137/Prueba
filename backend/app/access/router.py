"""Team roles, memberships, and invitation endpoints (P1.7)."""

from fastapi import APIRouter, Depends, status

from app.access import service
from app.access.schemas import (
    InvitationAccept,
    InvitationCreate,
    InvitationDecline,
    InvitationResponse,
    MemberResponse,
    MemberRoleUpdate,
    MyAccessResponse,
    RoleResponse,
    UserInvitationResponse,
)
from app.core.dependencies import CurrentUserDep, DbDep, SettingsDep
from app.core.errors import PermissionDeniedError
from app.core.queries import get_active
from app.core.ratelimit import rate_limit
from app.restaurants.models import Restaurant
from app.users.models import User
from app.users.schemas import DeletedResponse

router = APIRouter(tags=["access"])


@router.get("/api/restaurants/{restaurant_id}/my-access", response_model=MyAccessResponse)
def get_my_access(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> MyAccessResponse:
    """Return the authenticated user's role and effective privileges in a restaurant."""
    get_active(db, Restaurant, restaurant_id)
    return service.get_my_access(db, current_user, restaurant_id)


@router.get("/api/restaurants/{restaurant_id}/roles", response_model=list[RoleResponse])
def list_roles(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[RoleResponse]:
    """List roles available in a restaurant (requires active membership)."""
    get_active(db, Restaurant, restaurant_id)
    actor_role = service.require_restaurant_member(db, current_user, restaurant_id)
    return service.list_roles(db, restaurant_id, actor_role)


@router.get("/api/restaurants/{restaurant_id}/members", response_model=list[MemberResponse])
def list_members(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[MemberResponse]:
    """List active staff members of a restaurant (requires active membership)."""
    get_active(db, Restaurant, restaurant_id)
    actor_role = service.require_restaurant_member(db, current_user, restaurant_id)
    return service.list_members(db, restaurant_id, current_user, actor_role)


@router.patch(
    "/api/restaurants/{restaurant_id}/members/{user_id}",
    response_model=MemberResponse,
)
def update_member_role(
    restaurant_id: int,
    user_id: int,
    payload: MemberRoleUpdate,
    db: DbDep,
    current_user: CurrentUserDep,
) -> MemberResponse:
    """Change a team member's role (requires team.manage and non-escalation)."""
    get_active(db, Restaurant, restaurant_id)
    actor_role = service.require_privilege(db, current_user, restaurant_id, "team.manage")
    return service.update_member_role(
        db,
        restaurant_id=restaurant_id,
        target_user_id=user_id,
        new_role_code=payload.role_code,
        actor=current_user,
        actor_role=actor_role,
    )


@router.delete(
    "/api/restaurants/{restaurant_id}/members/{user_id}",
    response_model=DeletedResponse,
)
def remove_member(
    restaurant_id: int,
    user_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> DeletedResponse:
    """Remove a team member or leave voluntarily (blocks sole owner removal)."""
    get_active(db, Restaurant, restaurant_id)
    actor_role = service.require_restaurant_member(db, current_user, restaurant_id)
    service.remove_member(
        db,
        restaurant_id=restaurant_id,
        target_user_id=user_id,
        actor=current_user,
        actor_role=actor_role,
    )
    return DeletedResponse()


@router.post(
    "/api/restaurants/{restaurant_id}/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("team_invite", 20, 300))],
)
def create_invitation(
    restaurant_id: int,
    payload: InvitationCreate,
    db: DbDep,
    current_user: CurrentUserDep,
    settings: SettingsDep,
) -> InvitationResponse:
    """Invite a person by email with a role (requires team.manage and non-escalation)."""
    restaurant = get_active(db, Restaurant, restaurant_id)
    actor_role = service.require_privilege(db, current_user, restaurant.id, "team.manage")
    return service.create_invitation(
        db,
        settings,
        restaurant=restaurant,
        actor=current_user,
        actor_role=actor_role,
        email=payload.email,
        role_code=payload.role_code,
    )


@router.get(
    "/api/restaurants/{restaurant_id}/invitations",
    response_model=list[InvitationResponse],
)
def list_invitations(
    restaurant_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[InvitationResponse]:
    """List invitations for a restaurant (requires team.manage)."""
    get_active(db, Restaurant, restaurant_id)
    service.require_privilege(db, current_user, restaurant_id, "team.manage")
    return service.list_invitations(db, restaurant_id)


@router.post(
    "/api/restaurants/{restaurant_id}/invitations/{invitation_id}/revoke",
    response_model=InvitationResponse,
)
def revoke_invitation(
    restaurant_id: int,
    invitation_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> InvitationResponse:
    """Revoke a pending restaurant invitation (requires team.manage)."""
    get_active(db, Restaurant, restaurant_id)
    actor_role = service.require_privilege(db, current_user, restaurant_id, "team.manage")
    return service.revoke_invitation(
        db,
        restaurant_id=restaurant_id,
        invitation_id=invitation_id,
        actor_role=actor_role,
    )


@router.get("/api/users/{user_id}/invitations", response_model=list[UserInvitationResponse])
def list_user_invitations(
    user_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> list[UserInvitationResponse]:
    """List pending invitations addressed to the authenticated user's email."""
    target = get_active(db, User, user_id)
    if target.id != current_user.id:
        raise PermissionDeniedError("Solo puedes consultar tus propias invitaciones.")
    return service.list_user_invitations(db, target)


@router.get(
    "/api/invitations/by-token/{token}",
    response_model=UserInvitationResponse,
    dependencies=[Depends(rate_limit("invite_preview", 30, 300))],
)
def preview_invitation(
    token: str,
    db: DbDep,
) -> UserInvitationResponse:
    """Return invitation preview metadata for an invitation link."""
    return service.preview_invitation_by_token(db, token)


@router.post(
    "/api/invitations/accept",
    response_model=MemberResponse,
    dependencies=[Depends(rate_limit("invite_accept", 10, 300))],
)
def accept_invitation(
    payload: InvitationAccept,
    db: DbDep,
    current_user: CurrentUserDep,
) -> MemberResponse:
    """Accept a pending invitation by token matching the authenticated user's email."""
    return service.accept_invitation(db, user=current_user, raw_token=payload.token)


@router.post(
    "/api/invitations/decline",
    response_model=InvitationResponse,
    dependencies=[Depends(rate_limit("invite_decline", 10, 300))],
)
def decline_invitation(
    payload: InvitationDecline,
    db: DbDep,
    current_user: CurrentUserDep,
) -> InvitationResponse:
    """Decline a pending invitation by token matching the authenticated user's email."""
    return service.decline_invitation_by_token(db, user=current_user, raw_token=payload.token)


@router.post(
    "/api/invitations/{invitation_id}/accept",
    response_model=MemberResponse,
    dependencies=[Depends(rate_limit("invite_accept", 10, 300))],
)
def accept_invitation_by_id(
    invitation_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> MemberResponse:
    """Accept a pending invitation by ID matching the authenticated user's email."""
    return service.accept_invitation_by_id(db, user=current_user, invitation_id=invitation_id)


@router.post(
    "/api/invitations/{invitation_id}/decline",
    response_model=InvitationResponse,
    dependencies=[Depends(rate_limit("invite_decline", 10, 300))],
)
def decline_invitation_by_id(
    invitation_id: int,
    db: DbDep,
    current_user: CurrentUserDep,
) -> InvitationResponse:
    """Decline a pending invitation by ID matching the authenticated user's email."""
    return service.decline_invitation_by_id(db, user=current_user, invitation_id=invitation_id)
