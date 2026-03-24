import uuid
from typing import Any, Optional
from datetime import datetime, timezone

from fastapi import (
    APIRouter, Depends, HTTPException, 
    BackgroundTasks, status, Request,
)
from sqlmodel import col, delete, func, select
from sqlalchemy.exc import IntegrityError

from app.crud import user as user_crud
from app.crud import project as project_crud
from app.api.deps import (
    CurrentUser,
    SessionDep,
    get_current_active_superuser,
    require_permission,
    require_project_permission,
    require_project_organization_permission
)
from app.core.config import settings
from app.core.security import get_password_hash, verify_password
from app.models.user import User
from app.schema.message import Message
from app.schema.project import (
    ProjectCreate,
    ProjectType,
    ProjectCreateResponse,
    ProjectPublic,
    ProjectsPublic,
    ProjectInviteCreate, ProjectInviteAcceptRequest,
    ProjectOrgAttachIn, ProjectOrgAttachResponse,
    ProjectOrgPublic,ProjectOrgsPublic, ProjectMembersPublic, PaginatedProjectsWithOrgCountResponse
)


from app.schema.user import UserCreate, VerifiedUserCreate
from app.core.access_engine import access_control
from app.utils import generate_project_number, generate_project_invite_email, send_email, get_prev_next_page_num, build_url
from app.core.enums.access_control import Resource, Action
from app.models.project import ProjectInvite
from app.utils import generate_token, hash_token, invite_expires_at
from app.core.enums.user import UserRole
from app.schema.organization import PaginatedOrganizationsResponse
from app.crud import organization as org_crud


router = APIRouter(prefix="/project", tags=["Projects"])


@router.get(
    "/organizations",
    name="read_projects_with_organizations",
    response_model=PaginatedProjectsWithOrgCountResponse,
)
def read_projects_with_organizations(
    *,
    request: Request,
    session: SessionDep,
    current_user: CurrentUser,
    page: Optional[int] = None,
    page_size: Optional[int] = None,
) -> Any:
    """
    Retrieve all projects the user belongs to, and for each project, include
    all organizations attached to that project (DB-level aggregation).
    If page/page_size are None -> returns everything (no pagination).
    """
    payload = project_crud.get_projects_with_org_count(
        request=request,
        session=session,
        user=current_user,
        page=page,
        page_size=page_size,
    )
    return payload
# PaginatedProjectsWithOrganizationsResponse(**payload)

@router.get(
    "",
    # dependencies=[Depends(require_permission(resource=Resource.PROJECT, action=Action.READ))],
    # response_model=ProjectsPublic,
)
def read_projects(*, request: Request, session: SessionDep, current_user: CurrentUser, page: Optional[int] = None, page_size: Optional[int] = None) -> Any:
    """
    View all Projects .
    """

    # if (page is None) ^ (page_size is None): # only one provided
    #     raise HTTPException(
    #         status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
    #         detail="Both 'page' and 'page_size' must be provided together",
    # )
    projects = project_crud.get_projects(request=request, session=session, user=current_user, page=page, page_size=page_size)
    projects.update({"user_id":current_user.id})
    return projects


@router.post("/create", dependencies=[Depends(require_permission(resource=Resource.PROJECT, action=Action.CREATE))])
async def create_project(*, session: SessionDep, current_user: CurrentUser, project_in: ProjectCreate) -> Any:
    """
    Create new project
    """
    project_number = generate_project_number()

    project = project_crud.get_project_by_number(session=session, project_number=project_number, user=current_user)

    if project:
        raise HTTPException(
            status_code=400,
            detail="The project with this number already exists in the system.",
        )

    project = project_crud.create_project(session=session, project_in=project_in, project_number=project_number, user=current_user)

    if not project:
        raise HTTPException(status_code=400, detail="Failed to create project")
    
    # project_crud.upsert_project_member(
    #     session=session, project_id=project.id,
    #     user_id=current_user.id, role=current_user.role, invite=invite, 
    #     invited_by_user_id=current_user.id, accepted_at=project.created_at
    #     )

    project_crud.upsert_project_member(
    session=session, project_id=project.id,
    user_id=current_user.id, role=current_user.role, 
    invited_by_user_id=current_user.id, accepted_at=project.created_at
    )
    
    return ProjectCreateResponse(message="Project Created Successfully", data=project)

from app.models.organization import Department

@router.post("/{project_id}/invite", dependencies=[Depends(require_project_permission(resource=Resource.PROJECT, action=Action.SEND_INVITE))], status_code=status.HTTP_201_CREATED)
async def invite_to_project(
    *, project_id: uuid.UUID, session: SessionDep, 
    current_user: CurrentUser, invite_in: ProjectInviteCreate, background_task: BackgroundTasks
) -> Any:
    """
    Invite users to the project
    """
    project = project_crud.get_project_by_id(session=session, project_id=project_id)

    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Sanitizing invite to ensure Admin can only invite users to their own organization
    inviter = project_crud.get_project_member(session=session, project_id=project_id, user=current_user)
    
    assigned_org_id = invite_in.organization_id
    assigned_dept_id = invite_in.department_id

    if inviter and inviter.role == UserRole.ADMIN.value:
        print(f"Inviter: {inviter.role}")
        assigned_org_id = inviter.organization_id

        if assigned_dept_id:
            dept = session.get(Department, assigned_dept_id)
            if not dept or dept.organization_id != assigned_org_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid department")
        invite_in.organization_id = inviter.organization_id

    invitee = user_crud.get_user_by_email(session=session, email=invite_in.email)
    project_member = None
    if invitee:
        project_member = project_crud.get_project_member(session=session, project_id=project_id, user=invitee)

    if project_member:
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of the project"
        )

    existing_invite = project_crud.is_project_invite_existing(session=session, project_id=project_id, invitee_email=invite_in.email)

    if existing_invite:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="There is already an invite for this user to this project"
        )
    
    token = generate_token()
    token_hash = hash_token(token, pepper=settings.OTP_PEPPER)

    invite = ProjectInvite(
        project_id=project_id,
        organization_id=invite_in.organization_id,
        department_id=assigned_dept_id,
        invitee_email=invite_in.email,
        token_hash=token_hash,
        invited_by_user_id=current_user.id,
        role=invite_in.role,
        expires_at=invite_expires_at(),
    )
    session.add(invite)
    session.commit()

    invite_url = f"{settings.FRONTEND_HOST}/invites/accept?token={token}"
    role_string = invite_in.role.value if hasattr(invite_in.role, "value") else str(invite_in.role)
    invite_email = generate_project_invite_email(email_to=invite.invitee_email, role=role_string.title(), invite_url=invite_url, project_name=getattr(project, "name", None))

    background_task.add_task(
        send_email,
        email_to=invite.invitee_email,
        subject=invite_email.subject,
        html_content=invite_email.html_content,
    )

    return Message(message="Verification Email Sent")

@router.post("/invites/accept")
def accept_invite(
    token: str,
    payload: ProjectInviteAcceptRequest,
    session: SessionDep,
):
    token_hash = hash_token(token, pepper=settings.OTP_PEPPER)

    invite = project_crud.get_project_invite_by_token_hash(session=session, token_hash=token_hash)

    if not invite:
        raise HTTPException(status_code=404, detail="Invalid invite token")
    
    if invite.revoked_at is not None:
        raise HTTPException(status_code=400, detail="Invite has been revoked")
    
    if invite.consumed_at is not None:
        raise HTTPException(status_code=400, detail="Invite has already been accepted")
    
    if invite.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Invite has expired")

    project = project_crud.get_project_by_id(session=session, project_id=invite.project_id)

    if not project:
        raise HTTPException(status_code=404, detail="Project no longer exists")

    # Create/update user
    email = invite.invitee_email
    user = user_crud.get_user_by_email(session=session, email=invite.invitee_email)

    if not user:
        user_data = VerifiedUserCreate(
            email=email,
            full_name=payload.fullname,
            password=payload.password,
            is_verified=True,
            role=invite.role,
        )
        user = user_crud.create_user(session=session, user_create=user_data)
        # print(user_data.full_name)
    # return
    accepted_at = datetime.now(timezone.utc)
    project_crud.upsert_project_member(
        session=session, project_id=invite.project_id,
        user_id=user.id, role=invite.role, invite=invite, 
        invited_by_user_id=invite.invited_by_user_id, accepted_at=accepted_at
        )
    
    project_crud.upsert_org_member(
        session=session, 
        user_id=user.id, invite=invite, accepted_at=accepted_at,
        invited_by_user_id=invite.invited_by_user_id
        )

    invite.consumed_at = accepted_at

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Membership already exists or invite already processed")

    return Message(message="Invite accepted. Account verified and membership created.")



@router.post(
    "/{project_id}/organizations/{organization_id}",
    response_model=ProjectOrgAttachResponse,
    dependencies=[Depends(require_project_organization_permission(resource=Resource.PROJECT_ORGANIZATION, action=Action.CREATE))],
)
def attach_organization_to_project(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    project_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> Any:
    
    project_org = project_crud.get_project_org(session=session, project_id=project_id, organization_id=organization_id, current_user=current_user)
    
    if project_org:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Organization is already attached to the project")
    
    project_org = project_crud.attach_org_to_project(
        session=session,
        project_id=project_id,
        organization_id=organization_id,
        current_user=current_user,
    )
    return ProjectOrgAttachResponse(message="Organization attached to project successfully", data=project_org)

# @router.get(
#     "/{project_id}/organizations",
#     name="list_organizations_of_project",
#     response_model=ProjectOrgsPublic,
#     dependencies=[Depends(require_project_permission(resource=Resource.PROJECT_ORGANIZATION, action=Action.READ))],
# )
# def list_organizations(
#     *,
#     request: Request,
#     session: SessionDep,
#     current_user: CurrentUser,
#     project_id: uuid.UUID,
#     # only_active: bool = True,
#     page: int | None = None,
#     page_size: int | None = None,
# ) -> Any:
#     orgs_of_project =  project_crud.get_organizations_of_project(
#         request=request,
#         session=session,
#         project_id=project_id,
#         current_user=current_user,
#         page=page,
#         page_size=page_size,
#     )

#     orgs_of_project.update({"user_id": current_user.id})
#     return orgs_of_project

@router.get(
    "/{project_id}/members",
    response_model=ProjectMembersPublic,
    dependencies=[Depends(require_project_permission(resource=Resource.PROJECT, action=Action.READ))],
)
def view_project_memebers(
    *,
    request: Request,
    session: SessionDep,
    current_user: CurrentUser,
    project_id: uuid.UUID,
    page: int | None = None,
    page_size: int | None = None,
) -> Any:
    members = project_crud.get_project_members(session=session, project_id=project_id, current_user=current_user)

    return members

@router.get(
    "/{project_id}/organizations",
    name="list_organizations_of_project",
    # dependencies=[Depends(require_permission(resource=Resource.COMPANY, action=Action.READ))],
    response_model=PaginatedOrganizationsResponse,
)
def list_organizations(
    *, 
    request: Request, 
    project_id: uuid.UUID, 
    exclude_user_org: bool=True,
    session: SessionDep, 
    current_user: CurrentUser, 
    page: int | None = None, page_size: int | None = None) -> Any:
    """
    Retrieve organizations of a project.
    """

    user_org = None

    project = project_crud.get_project_by_id(
        session=session,
        project_id=project_id  
    )

    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This project doesn't exist")
    # print("project_id", project.name)
    if exclude_user_org:
        user_org = org_crud.get_organization_id_of_user_in_project(
            session=session,
            user_id=current_user.id,
            project_id=project_id
        )
    orgs = org_crud.get_organizations_of_project(
        request=request,
        session=session, 
        project_id=project_id,
        exclude_current_user_org=exclude_user_org,
        current_user_org_id=user_org if not user_org else user_org.id,
        page=page, 
        page_size=page_size
    )
    orgs.update({"user_id": current_user.id})
    result = PaginatedOrganizationsResponse(**orgs)
    return result

from app.schema.user import PaginatedUsersOrganizationResponse  
@router.get(
    "/{project_id}/organizations/{organization_id}/users",
    name="list_users_of_organization_in_project",
    response_model=PaginatedUsersOrganizationResponse,
)
def list_users_of_organization_in_project(
    *,
    request: Request,
    project_id: uuid.UUID,
    organization_id: uuid.UUID,
    page: int = 1,
    page_size: int = 10,
    role: Optional[str] = None,
    session: SessionDep,
    current_user: CurrentUser
) -> Any:
    """
    Retrieve users associated with an organization that is part of a project, with optional role filtering.
    """
    # Call the CRUD function to get the users of the project organization
    users_data = user_crud.get_users_of_organization_in_project(
        request=request,
        session=session,
        project_id=project_id,
        organization_id=organization_id,
        page=page,
        page_size=page_size,
        role=role
    )

    return users_data

# @router.patch("/me", response_model=UserPublic)
# def update_user_me(
#     *, session: SessionDep, user_in: UserUpdateMe, current_user: CurrentUser
# ) -> Any:
#     """
#     Update own user.
#     """

#     if user_in.email:
#         existing_user = user_crud.get_user_by_email(session=session, email=user_in.email)
#         if existing_user and existing_user.id != current_user.id:
#             raise HTTPException(
#                 status_code=409, detail="User with this email already exists"
#             )
#     user_data = user_in.model_dump(exclude_unset=True)
#     current_user.sqlmodel_update(user_data)
#     session.add(current_user)
#     session.commit()
#     session.refresh(current_user)
#     return current_user


# # @router.patch("/me/password", response_model=Message)
# # def update_password_me(
# #     *, session: SessionDep, body: UpdatePassword, current_user: CurrentUser
# # ) -> Any:
# #     """
# #     Update own password.
# #     """
# #     if not verify_password(body.current_password, current_user.hashed_password):
# #         raise HTTPException(status_code=400, detail="Incorrect password")
# #     if body.current_password == body.new_password:
# #         raise HTTPException(
# #             status_code=400, detail="New password cannot be the same as the current one"
# #         )
# #     hashed_password = get_password_hash(body.new_password)
# #     current_user.hashed_password = hashed_password
# #     session.add(current_user)
# #     session.commit()
# #     return Message(message="Password updated successfully")


# @router.get("/me")
# def read_user_me(current_user: CurrentUser) -> Any:
#     """
#     Get current user.
#     """
#     return UserResponse.model_validate(current_user)


# # @router.delete("/me", response_model=Message)
# # def delete_user_me(session: SessionDep, current_user: CurrentUser) -> Any:
# #     """
# #     Delete own user.
# #     """
# #     if current_user.is_superuser:
# #         raise HTTPException(
# #             status_code=403, detail="Super users are not allowed to delete themselves"
# #         )
# #     session.delete(current_user)
# #     session.commit()
# #     return Message(message="User deleted successfully")


# # @router.post("/signup", response_model=UserPublic)
# # def register_user(session: SessionDep, user_in: UserRegister) -> Any:
# #     """
# #     Create new user without the need to be logged in.
# #     """
# #     user = crud.get_user_by_email(session=session, email=user_in.email)
# #     if user:
# #         raise HTTPException(
# #             status_code=400,
# #             detail="The user with this email already exists in the system",
# #         )
# #     user_create = UserCreate.model_validate(user_in)
# #     user = crud.create_user(session=session, user_create=user_create)
# #     return user


# # @router.get("/{user_id}", response_model=UserPublic)
# # def read_user_by_id(
# #     user_id: uuid.UUID, session: SessionDep, current_user: CurrentUser
# # ) -> Any:
# #     """
# #     Get a specific user by id.
# #     """
# #     user = session.get(User, user_id)
# #     if user == current_user:
# #         return user
# #     if not current_user.is_superuser:
# #         raise HTTPException(
# #             status_code=403,
# #             detail="The user doesn't have enough privileges",
# #         )
# #     return user


# @router.patch(
#     "/{user_id}",
#     dependencies=[Depends(get_current_active_superuser)],
#     response_model=UserPublic,
# )
# def update_user(
#     *,
#     session: SessionDep,
#     user_id: uuid.UUID,
#     user_in: UserUpdate,
# ) -> Any:
#     """
#     Update a user.
#     """

#     db_user = session.get(User, user_id)
#     if not db_user:
#         raise HTTPException(
#             status_code=404,
#             detail="The user with this id does not exist in the system",
#         )
#     if user_in.email:
#         existing_user = user_crud.get_user_by_email(session=session, email=user_in.email)
#         if existing_user and existing_user.id != user_id:
#             raise HTTPException(
#                 status_code=409, detail="User with this email already exists"
#             )

#     db_user = user_crud.update_user(session=session, db_user=db_user, user_in=user_in)
#     return db_user


# # @router.delete("/{user_id}", dependencies=[Depends(get_current_active_superuser)])
# # def delete_user(
# #     session: SessionDep, current_user: CurrentUser, user_id: uuid.UUID
# # ) -> Message:
# #     """
# #     Delete a user.
# #     """
# #     user = session.get(User, user_id)
# #     if not user:
# #         raise HTTPException(status_code=404, detail="User not found")
# #     if user == current_user:
# #         raise HTTPException(
# #             status_code=403, detail="Super users are not allowed to delete themselves"
# #         )
# #     statement = delete(Item).where(col(Item.owner_id) == user_id)
# #     session.exec(statement)  # type: ignore
# #     session.delete(user)
# #     session.commit()
# #     return Message(message="User deleted successfully")

