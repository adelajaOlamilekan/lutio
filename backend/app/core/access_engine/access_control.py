from typing import Callable, Any
from app.models.user import User, UserRole
from app.core.enums.access_control import Resource, Action
from sqlmodel import Session
from app.crud.project import get_project_by_id, get_project_member
from app.models.project import Project, ProjectMember

Rule = Callable[[User, Resource, Action, dict[str, Any] | None, Session | None], bool]

def user_can_create_project(user: User, resource: Resource, action: Action, ctx=None, session: Session=None) -> bool:
    return (
        resource == Resource.PROJECT
        and action == Action.CREATE
        and user.role == UserRole.SUPERADMIN
    )

def user_can_send_project_invite(user: User, resource: Resource, action: Action, ctx=None, session: Session = None) -> bool:
    
    # print("Checking permission")
    if ctx is None:
        print("No context")
        return False

    if session is None:
        print("No session")
        return False
     
    project_id = ctx.get("project_id")
    if not project_id:
        return False
    
    # APP Admin can invite to project
    is_app_admin = (user.role == UserRole.APPADMIN)

    # Project Owner can invite to project
    project = ctx.get("project")

    if not project:
        return False
    
    is_project_owner = (project.user_id == user.id)
    
    print(f"is_project_owner:{is_project_owner}, project_user_id:{project.user_id}, user_id:{user.id}")

    # Project Admin can invite to project
    project_member = get_project_member(session=session, project_id=project_id, user=user)
    
    is_project_admin = getattr(project_member, "role", None) == UserRole.ADMIN.value
    
    print("Project Member Role", getattr(project_member, "role"), UserRole.ADMIN.value)
    # print(f"is_project_admin:{is_project_admin}")

    
    return(
        resource == Resource.PROJECT 
        and (is_app_admin or is_project_owner or is_project_admin)
        and action == Action.SEND_INVITE
    )
      
    # return (
    #     resource == Resource.PROJECT
    #     and action == Action.SEND_INVITE
    #     and user.role == UserRole.SUPERADMIN
    # )

def user_can_create_sector(user: User, resource: Resource, action: Action, ctx = None, session: Session=None) -> bool:
    return (
        resource == Resource.SECTOR
        and action == Action.CREATE
        and user.role == UserRole.SUPERADMIN
    )

def user_can_view_sector(user: User, resource: Resource, action: Action, ctx = None, session: Session=None) -> bool:
    return (
        resource == Resource.SECTOR
        and action == Action.READ
        and user.role == UserRole.SUPERADMIN
    )

def user_can_view_project(user: User, resource: Resource, action: Action, ctx = None, session: Session=None) -> bool:
    return (
        resource == Resource.PROJECT
        and action == Action.READ
        and user.role == UserRole.SUPERADMIN
    )

def user_can_create_company(user: User, resource: Resource, action: Action, ctx = None, session: Session=None) -> bool:
    return (
        resource == Resource.COMPANY
        and action == Action.CREATE
        and user.role == UserRole.SUPERADMIN
    )

def user_can_view_company(user: User, resource: Resource, action: Action, ctx = None, session: Session=None) -> bool:
    return (
        resource == Resource.COMPANY
        and action == Action.READ
        and user.role == UserRole.SUPERADMIN
    )

def user_can_attach_company_to_project(user: User, resource: Resource, action: Action, ctx = None, session: Session=None) -> bool:
    if ctx is None:
        return False

    if session is None:
        return False
     
    # project_id = ctx.get("project")
    # if not project_id:
    #     return False
    
    # APP Admin can invite to project
    is_app_admin = (user.role == UserRole.APPADMIN)

    # Project Owner can invite to project
    project = ctx.get("project")
    organization = ctx.get("organization")

    if project is None or organization is None:
        return False
    
    
    is_project_creator = (project.user_id == user.id)
    is_organization_creator = (organization.user_id == user.id)

    print(f"is_project_owner:{is_project_creator}, project_user_id:{project.user_id}, user_id:{user.id}")

    # Project Admin can invite to project
    # project_member = get_project_member(session=session, project_id=project_id, user=user)
    
    # is_project_admin = getattr(project_member, "role", None) == UserRole.ADMIN
    
    # print(f"is_project_admin:{is_project_admin}")

    
    return(
        resource == Resource.PROJECT_ORGANIZATION 
        and (is_app_admin or (is_project_creator and is_organization_creator))
        and action == Action.CREATE
    )

def user_can_view_companies_of_project(user: User, resource: Resource, action: Action, ctx = None, session: Session=None) -> bool:
    if ctx is None:
        return False

    if session is None:
        return False
     
    # project_id = ctx.get("project")
    # if not project_id:
    #     return False
    
    # APP Admin can invite to project
    is_app_admin = (user.role == UserRole.APPADMIN)

    # Project Owner can invite to project
    project = ctx.get("project")
    # organization = ctx.get("organization")

    if project is None:
        return False
    
    
    is_project_creator = (project.user_id == user.id)
    # is_organization_creator = (organization.user_id == user.id)

    print(f"is_project_owner:{is_project_creator}, project_user_id:{project.user_id}, user_id:{user.id}")

    # Project Admin can invite to project
    # project_member = get_project_member(session=session, project_id=project_id, user=user)
    
    # is_project_admin = getattr(project_member, "role", None) == UserRole.ADMIN
    
    # print(f"is_project_admin:{is_project_admin}")

    
    return(
        resource == Resource.PROJECT_ORGANIZATION 
        and (is_app_admin or is_project_creator)
        and action == Action.READ
    )

POLICIES: list[Rule] = [
    user_can_create_project,
    user_can_create_sector,
    user_can_view_sector,
    user_can_view_project,
    user_can_create_company,
    user_can_view_company,
    user_can_send_project_invite,
    user_can_attach_company_to_project,
    user_can_view_companies_of_project,
]

def check_permission(
        *,
        user: User,
        resource: Resource,
        action: Action,
        ctx: dict[str, Any] | None = None,
        session: Session | None = None
) -> bool:
    for rule in POLICIES:
        if rule(user, resource, action, ctx, session):
            return True
    return False
