import uuid
from typing import Any, Optional, Union, Dict

from sqlmodel import Session, select, func

from app.core.security import get_password_hash, verify_password
from app.models.project import Project
from app.models.user import User
from app.schema.organization import SectorCreate, OrganizationCreate, OrganizationUpdate
from app.models.organization import Sector, Organization, OrganizationMember
from app.models.project import ProjectOrganization
from sqlalchemy.exc import NoResultFound

from app.core.constants import PAGE_LIMIT
from app.utils import build_url, get_prev_next_page_num

from fastapi import HTTPException, status, Request
from math import ceil


# def create_user(*, session: Session, user_create: UserCreate) -> User:
#     data = user_create.model_dump(exclude={"password"})

#     db_obj = User(
#         **data, hashed_password=get_password_hash(user_create.password)
#     )
#     session.add(db_obj)
#     session.commit()
#     session.refresh(db_obj)
#     return db_obj


# def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> User:
#     user_data = user_in.model_dump(exclude_unset=True)
#     extra_data = {}
#     if "password" in user_data:
#         password = user_data["password"]
#         hashed_password = get_password_hash(password)
#         extra_data["hashed_password"] = hashed_password
#     db_user.sqlmodel_update(user_data, update=extra_data)
#     session.add(db_user)
#     session.commit()
#     session.refresh(db_user)
#     return db_user


# def get_user_by_email(*, session: Session, email: str) -> User | None:
#     statement = select(User).where(User.email == email)
#     session_user = session.exec(statement).first()
#     return session_user


# def authenticate(*, session: Session, email: str, password: str) -> User | None:
#     db_user = get_user_by_email(session=session, email=email)
#     if not db_user:
#         return None
#     if not verify_password(password, db_user.hashed_password):
#         return None
#     return db_user

# def verify_user(*, session: Session, email: str):
#     db_user = get_user_by_email(session=session, email=email)
#     if not db_user:
#         return False
#     db_user.is_verified = True
#     session.add(db_user)
#     session.commit()
#     session.refresh(db_user)

#     if db_user.is_verified:
#         return True
#     else:
#         return False

# def create_item(*, session: Session, item_in: ItemCreate, owner_id: uuid.UUID) -> Item:
#     db_item = Item.model_validate(item_in, update={"owner_id": owner_id})
#     session.add(db_item)
#     session.commit()
#     session.refresh(db_item)
#     return db_item

def get_sector_by_name(*, session: Session, sector_name: str, user: User)->Project:
    statement = select(Sector).where(Sector.name == sector_name, Sector.user_id == user.id)
    project = session.exec(statement).first()
    return project

def create_sector(*, session: Session, sector_in: SectorCreate, user: User) -> Sector:
    sector = Sector(**sector_in.model_dump(), user_id = user.id)
    session.add(sector)
    session.commit()
    session.refresh(sector)
    return sector

def get_sectors(*, session: Session, user: User, skip: int=0, limit:int =100) -> dict[str, Any]:
    count_statement = select(func.count()).select_from(Sector)
    count = session.exec(count_statement).one()

    statement = select(Sector).where(Sector.user_id==user.id).offset(skip).limit(limit)
    sectors = session.exec(statement).all()
    return {"data": sectors, "count": count}

def get_organization_name(*, session: Session, organization_name: str, user: User)->Organization:
    statement = select(Organization).where(Organization.name == organization_name, Sector.user_id == user.id)
    organization = session.exec(statement).first()
    return organization

def get_organization_by_id(*, session: Session, organization_id: uuid.UUID, user:User|None= None) -> Organization:
    #get all organizations in application
    if user is None:  
        return session.exec(
            select(Organization).where(Organization.id==organization_id)
        ).first()
    return session.exec(
            select(Organization).where(Organization.id==organization_id, Organization.user_id == user.id)
        ).first()

def create_sector(*, session: Session, sector_in: SectorCreate, user: User) -> Sector:
    sector = Sector(**sector_in.model_dump(), user_id = user.id)
    session.add(sector)
    session.commit()
    session.refresh(sector)
    return sector

def create_organization(*, session: Session, org_in: OrganizationCreate, user: User) -> Organization:
    org = Organization(**org_in.model_dump(), user_id = user.id)
    session.add(org)
    session.commit()
    session.refresh(org)
    return org

def get_organizations(*, session: Session, user: User, skip: int=0, limit:int =100) -> dict[str, Any]:
    count_statement = select(func.count()).select_from(Organization)
    count = session.exec(count_statement).one()

    statement = select(Organization).where(Organization.user_id==user.id).offset(skip).limit(limit)
    sectors = session.exec(statement).all()
    return {"data": sectors, "count": count}



def get_organization_id_of_user_in_project(
    session: Session,
    user_id: uuid.UUID,
    project_id: uuid.UUID
) -> Optional[Organization]:
    """
    Check if a user is part of the project and return the organization ID if they are.
    
    Args:
        session: The database session.
        user_id: The ID of the user.
        project_id: The ID of the project.
    
    Returns:
        Optional[UUID]: The organization ID the user belongs to within the project, or None if not part of the project.
    """
    try:
        # Query to check if the user is part of the project and fetch the organization ID
        stmt = select(Organization)\
        .join(ProjectOrganization, Organization.id == ProjectOrganization.organization_id)\
        .join(OrganizationMember, Organization.id == OrganizationMember.organization_id)\
        .where(
            ProjectOrganization.project_id == project_id,
            OrganizationMember.user_id == user_id,
            ProjectOrganization.is_active == True,
        )
        # # Execute the query
        # organization_id = session.exec(stmt).first()

        # # If user is part of the project and organization, return the organization_id
        # if organization_id:
        #     return organization_id  # Since select returns a tuple

        # # If no result is found, return None
        # return None

        return session.exec(stmt).one()
    except NoResultFound:
        # If no result is found, return None
        return None

# def get_sectors_count


# def delete_project(*, session: Session, )


def get_organizations_of_project(
    *,
    request: Request,
    session: Session,
    project_id: uuid.UUID,
    exclude_current_user_org: bool = False,
    current_user_org_id: uuid.UUID = None,
    page: Optional[int] = 1,
    page_size: Optional[int] = 10
) -> dict[str, Any]:
    """
    This function returns the organizations attached to a project.
    It excludes the current user's organization if `exclude_current_user_org` is True.
    Supports pagination.
    """

    # Count the total number of organizations attached to the project
    count_query = select(func.count()).select_from(ProjectOrganization).join(Organization).where(ProjectOrganization.project_id == project_id)
    
    if exclude_current_user_org and current_user_org_id:
        count_query = count_query.where(ProjectOrganization.organization_id != current_user_org_id)
    
    count = session.exec(count_query).one()

    if page is None and page_size is None:
        stmt = select(
            Organization.id.label("organization_id"),
            Organization.name.label("organization_name"),
            Organization.organization_email.label("organization_email"),
            Organization.country.label("organization_country"),
            Organization.address.label("organization_address"),
            ProjectOrganization.is_active.label("is_active"),
            ProjectOrganization.is_deleted.label("is_deleted"),
            ProjectOrganization.created_at.label("created_at"),
            ProjectOrganization.updated_at.label("updated_at")
        ).select_from(ProjectOrganization).join(Organization, ProjectOrganization.organization_id == Organization.id) \
            .where(ProjectOrganization.project_id == project_id)

        if exclude_current_user_org and current_user_org_id:
            stmt = stmt.where(ProjectOrganization.organization_id != current_user_org_id)

        rows = session.exec(stmt).all()

        # Unpack the data into a list of dictionaries
        organizations = [
            {
                "organization_id": row.organization_id,
                "organization_name": row.organization_name,
                "organization_email": row.organization_email,
                "organization_country": row.organization_country,
                "organization_address": row.organization_address,
                "is_active": row.is_active,
                "is_deleted": row.is_deleted,
                "created_at": row.created_at,
                "updated_at": row.updated_at
            }
            for row in rows
        ]

        return {
            "count": count,
            "data": organizations,
            "total_pages": None,
            "page": None,
            "next_page": None,
            "prev_page": None
        }

    # --- sanitize inputs ---
    page = max(page, 1)
    page_size = min(max(page_size or 10, 1), 100)  # Default to 10 if page_size is None, with a max of 100
    offset = (page - 1) * page_size

    total_pages = max(ceil(count / page_size), 1) if count else 0

    if count == 0:
        # only page=1 is acceptable
        if page != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Page {page} is out of range. There are no results.",
            )
        # page=1 is fine; return empty set
        return {
            "data": [],
            "count": 0,
            "page": 1,
            "page_size": page_size,
            "total_pages": 0,
            "prev_page": None,
            "next_page": None
        }

    if page > total_pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Page {page} is out of range.",
        )

    # Query organizations with pagination and join conditions
    stmt = select(
        Organization.id.label("organization_id"),
        Organization.name.label("organization_name"),
        Organization.organization_email.label("organization_email"),
        Organization.country.label("organization_country"),
        Organization.address.label("organization_address"),
        ProjectOrganization.is_active.label("is_active"),
        ProjectOrganization.is_deleted.label("is_deleted"),
        ProjectOrganization.created_at.label("created_at"),
        ProjectOrganization.updated_at.label("updated_at")
    ).select_from(ProjectOrganization).join(Organization, ProjectOrganization.organization_id == Organization.id) \
        .where(ProjectOrganization.project_id == project_id) \
        .offset(offset).limit(page_size)

    if exclude_current_user_org and current_user_org_id:
        stmt = stmt.where(ProjectOrganization.organization_id != current_user_org_id)

    organizations = session.exec(stmt).all()

    # Unpack the data into a list of dictionaries
    organization_data = [
        {
            "organization_id": org.organization_id,
            "organization_name": org.organization_name,
            "organization_email": org.organization_email,
            "organization_country": org.organization_country,
            "organization_address": org.organization_address,
            "is_active": org.is_active,
            "is_deleted": org.is_deleted,
            "created_at": org.created_at,
            "updated_at": org.updated_at
        }
        for org in organizations
    ]

    # --- prev/next logic ---
    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

    prev_page = build_url(
        request=request,
        endpoint_func_name="list_organizations_of_project",
        path_params={"project_id": project_id},
        query_params={"page": prev_page_num, "page_size": page_size}
    ) if prev_page_num else None

    next_page = build_url(
        request=request,
        endpoint_func_name="list_organizations_of_project",
        path_params={"project_id": project_id},
        query_params={"page": next_page_num, "page_size": page_size}
    ) if next_page_num else None

    return {
        "data": organization_data,
        "count": count,
        "page": page,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page
    }


# from sqlmodel import Session, select, func
# from fastapi import HTTPException, status
from app.models.organization import Department, OrganizationMember
from app.core.enums.user import UserRole
from app.schema.organization import DepartmentCreate

# class DepartmentCRUD:
def create_department(
        session: Session, obj_in: DepartmentCreate, current_user_id: uuid.UUID
) -> Department:
    # Verify user is an Admin of the organization
    admin_check = session.exec(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == obj_in.organization_id,
            OrganizationMember.user_id == current_user_id,
            OrganizationMember.role == UserRole.ADMIN.value
        )
    ).first()

    if not admin_check:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions to create a department for this organization"
        )

    # Check for duplicate names within the same org
    existing = session.exec(
        select(Department).where(
            Department.name == obj_in.name,
            Department.organization_id == obj_in.organization_id
        )
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Department name already exists in this organization")

    db_obj = Department.model_validate(obj_in)
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj

def get_admin_departments(
        session: Session, organization_id: uuid.UUID, current_user_id: uuid.UUID
) -> list[Department]:
    # Verify the user has access to this organization
    membership = session.exec(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.user_id == current_user_id
        )
    ).first()

    if not membership:
        raise HTTPException(status_code=403, detail="Access denied to this organization")

    statement = select(Department).where(Department.organization_id == organization_id)
    return session.exec(statement).all()

def get_org_admin_user_ids(session: Session, organization_id: uuid.UUID) -> list[uuid.UUID]:
    rows = session.exec(
        select(OrganizationMember.user_id).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.role == UserRole.ADMIN
        )
    ).all()
    if not rows:
        raise HTTPException(400, "Organization has no admins configured")
    return list(rows)

def is_user_in_department(session: Session, organization_id: uuid.UUID, department_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    m = session.exec(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.department_id == department_id,
            OrganizationMember.user_id == user_id
        )
    ).first()
    return m is not None


def get_department_by_id(*, session: Session, organization_id: uuid.UUID, department_id: uuid.UUID) -> Department:

    return session.exec(
            select(Department).where(Department.id==department_id, Department.organization_id == organization_id)
        ).first()


def update_organization(
        *, 
        session: Session, 
        db_obj: Organization, 
        obj_in: Union[OrganizationUpdate, Dict[str, Any]]
    ) -> Organization:
        """
        Updates an existing organization record partially.
        """
        if isinstance(obj_in, dict):
            update_data = obj_in
        else:
            update_data = obj_in.model_dump(exclude_unset=True)

        # 2. Extract current data to a dictionary for comparison/logic if needed
        # db_data = db_obj.model_dump() 

        # 3. Iterate over the update data and update the database object
        for field in update_data:
            if hasattr(db_obj, field):
                setattr(db_obj, field, update_data[field])

        # 4. Add, commit, and refresh to get the latest state from the DB
        session.add(db_obj)
        session.commit()
        session.refresh(db_obj)
        
        return db_obj