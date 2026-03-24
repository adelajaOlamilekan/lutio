import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status, Request
from sqlmodel import col, delete, func, select

from app.crud import user as user_crud
from app.crud import organization as organization_crud
from app.api.deps import (
    CurrentUser,
    SessionDep,
    get_current_active_superuser,
    require_permission
)
from app.core.config import settings
from app.core.security import get_password_hash, verify_password
from app.models.user import User
from app.schema.message import Message
from app.schema.organization import (
   SectorCreate, 
   SectorCreateResponse,
   SectorsPublic, 
   OrganizationCreate, OrganizationCreateResponse, 
   OrganizationsPublic, PaginatedOrganizationsResponse, OrganizationUpdate
)
from app.core.access_engine import access_control
from app.utils import generate_project_number, convert_text_case
from app.core.enums.access_control import Resource, Action
from app.core.enums.common import Case

router = APIRouter(prefix="/organization", tags=["Organizations"])


@router.get(
    "/sectors",
    dependencies=[Depends(require_permission(resource=Resource.SECTOR, action=Action.READ))],
    response_model=SectorsPublic,
)
def read_sectors(*, session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100) -> Any:
    """
    Retrieve sectors.
    """

    sectors =  organization_crud.get_sectors(session=session, user= current_user, skip=skip, limit=limit)
    sectors.update({"user_id": current_user.id})
    return sectors

@router.post("/sector/create", dependencies=[Depends(require_permission(resource=Resource.SECTOR, action=Action.CREATE))])
async def create_sector(*, session: SessionDep, current_user: CurrentUser, sector_in: SectorCreate) -> Any:
    """
    Create new sector
    """
    sector = organization_crud.get_sector_by_name(session=session, sector_name=sector_in.name, user=current_user)

    if sector:
        raise HTTPException(
            status_code=400,
            detail="The sector with this name already exists in the system.",
        )

    sector = organization_crud.create_sector(session=session, sector_in=sector_in, user=current_user)

    if not sector:
        raise HTTPException(status_code=400, detail="Failed to create project")
    
    return SectorCreateResponse(message="Sector Created Successfully", data=sector)

@router.post("/create", dependencies=[Depends(require_permission(resource=Resource.COMPANY, action=Action.CREATE))])
async def create_organization(*, session: SessionDep, current_user: CurrentUser, organization_in: OrganizationCreate) -> Any:
    """
    Create new organization
    """
    org = organization_crud.get_organization_name(session=session, organization_name=organization_in.name, user=current_user)

    if org:
        raise HTTPException(
            status_code=400,
            detail="The organization with this name already exists in the system.",
        )

    org = organization_crud.create_organization(session=session, org_in=organization_in, user=current_user)

    if not org:
        raise HTTPException(status_code=400, detail="Failed to create organization")
    
    return OrganizationCreateResponse(message="Organization Created Successfully", data=org)

@router.patch("/{organization_id}") #dependencies=[Depends(require_permission(resource=Resource.COMPANY, action=Action.CREATE))]
async def update_organization(
    *, 
    session: SessionDep, 
    current_user: CurrentUser, 
    organization_id: uuid.UUID,
    organization_in: OrganizationUpdate
) -> Any:
    """
    Update an existing organization
    """
    db_org = organization_crud.get_organization_by_id(session=session, organization_id=organization_id)
    if not db_org:
        raise HTTPException(status_code=404, detail="Organization not found")

    if organization_in.name:
        existing_name = organization_crud.get_organization_name(
            session=session, 
            organization_name=organization_in.name, 
            user=current_user
        )
        # Ensure we aren't "finding" the same organization we are currently updating
        if existing_name and existing_name.id != organization_id:
            raise HTTPException(
                status_code=400,
                detail="The organization with this name already exists in the system.",
            )
    updated_org = organization_crud.update_organization(
        session=session, 
        db_obj=db_org, 
        obj_in=organization_in
    )

    if not updated_org:
        raise HTTPException(status_code=400, detail="Failed to update organization")
    
    return OrganizationCreateResponse(message="Organization Updated Successfully", data=updated_org)

@router.get(
    "",
    dependencies=[Depends(require_permission(resource=Resource.COMPANY, action=Action.READ))],
    response_model=OrganizationsPublic,
)
def read_organizations(*, session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100) -> Any:
    """
    Retrieve organizations.
    """

    orgs = organization_crud.get_organizations(session=session, user= current_user, skip=skip, limit=limit)
    orgs.update({"user_id": current_user.id})
    return orgs

# @router.get(
#     "/project/{project_id}",
#     # dependencies=[Depends(require_permission(resource=Resource.COMPANY, action=Action.READ))],
#     response_model=PaginatedOrganizationsResponse,
# )
# def read_project_organizations(*, request: Request, project_id: uuid.UUID, exclude_user_org: bool=True, session: SessionDep, current_user: CurrentUser, page: int = 0, page_size: int = 10) -> Any:
#     """
#     Retrieve organizations of a project.
#     """

#     user_org_id = None
#     if exclude_user_org:
#         user_org_id = organization_crud.get_organization_id_of_user_in_project(
#             session=session,
#             user_id=current_user.id,
#             project_id=project_id
#         )
#     orgs = organization_crud.get_organizations_of_project(
#         request=request,
#         session=session, 
#         project_id=project_id,
#         exclude_current_user_org=exclude_user_org,
#         current_user_org_id=user_org_id,
#         page=page, 
#         page_size=page_size
#     )
#     orgs.update({"user_id": current_user.id})
#     result = PaginatedOrganizationsResponse(orgs)
#     return result


# @router.post("/", dependencies=[Depends(require_permission(resource=Resource.COMPANY, action=Action.CREATE))])
# async def create_organization(*, session: SessionDep, current_user: CurrentUser, organization_in: OrganizationCreate) -> Any:
#     """
#     Create new organization
#     """
#     org = organization_crud.get_organization_name(session=session, organization_name=organization_in.name, user=current_user)

#     if org:
#         raise HTTPException(
#             status_code=400,
#             detail="The organization with this name already exists in the system.",
#         )

#     org = organization_crud.create_organization(session=session, org_in=organization_in, user=current_user)

#     if not org:
#         raise HTTPException(status_code=400, detail="Failed to create organization")
    
#     return OrganizationCreateResponse(message="Organization Created Successfully", data=org)

from app.schema.organization import DepartmentCreate, DepartmentCreateResponse, DepartmentsPublic

@router.post("/department", response_model=DepartmentCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_department(
    *, 
    session: SessionDep, 
    current_user: CurrentUser, 
    dept_in: DepartmentCreate
):
    """
    Create a new department within an organization. 
    Only Organization Admins can perform this action.
    """
    department = organization_crud.create_department(
        session=session, obj_in=dept_in, current_user_id=current_user.id
    )
    return {"message": "Department created successfully", "data": department}

@router.get("/{organization_id}/departments", response_model=DepartmentsPublic)
async def get_organization_departments(
    *,
    organization_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser
):
    """
    Retrieve all departments for a specific organization.
    """
    departments = organization_crud.get_admin_departments(
        session=session, 
        organization_id=organization_id, 
        current_user_id=current_user.id
    )
    return {"count": len(departments), "data": departments}