import uuid
from typing import Any, Optional
from sqlmodel import Session, select, func
from app.core.security import get_password_hash, verify_password
from app.models.user import User
from app.schema.user import UserCreate, UserUpdate, VerifiedUserCreate
from fastapi import HTTPException, status, Request
from app.models.project import ProjectMember, ProjectOrganization
from app.models.organization import OrganizationMember, Organization
from app.utils import build_url, get_prev_next_page_num
from math import ceil

def create_user(*, session: Session, user_create: UserCreate | VerifiedUserCreate) -> User:
    data = user_create.model_dump(exclude={"password"})

    db_obj = User(
        **data, hashed_password=get_password_hash(user_create.password)
    )
    session.add(db_obj)
    session.commit()
    session.refresh(db_obj)
    return db_obj


def update_user(*, session: Session, db_user: User, user_in: UserUpdate) -> User:
    user_data = user_in.model_dump(exclude_unset=True)
    extra_data = {}
    if "password" in user_data:
        password = user_data["password"]
        hashed_password = get_password_hash(password)
        extra_data["hashed_password"] = hashed_password
    db_user.sqlmodel_update(user_data, update=extra_data)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user


def get_user_by_email(*, session: Session, email: str) -> User | None:
    # Use func.lower on both the column and the input parameter
    statement = select(User).where(
        func.lower(User.email) == email.lower(), 
        User.is_deleted == False
    )
    session_user = session.exec(statement).first()
    return session_user

def get_user_by_id(*, session: Session, id:uuid.UUID) -> User | None:
    statement = select(User).where(User.id == id, User.is_deleted==False)
    user = session.exec(statement).first()
    return user


def authenticate(*, session: Session, email: str, password: str) -> User | None:
    db_user = get_user_by_email(session=session, email=email)
    if not db_user:
        return None
    if not verify_password(password, db_user.hashed_password):
        return None
    return db_user

def verify_user(*, session: Session, email: str):
    db_user = get_user_by_email(session=session, email=email)
    if not db_user:
        return False
    db_user.is_verified = True
    session.add(db_user)
    session.commit()
    session.refresh(db_user)

    if db_user.is_verified:
        return True
    else:
        return False



def get_users_of_organization_in_project(
    *,
    request: Request,
    session: Session,
    project_id: uuid.UUID,
    organization_id: uuid.UUID,
    page: int = 1,
    page_size: int = 10,
    role: Optional[str] = None
) -> dict[str, any]:
    """
    Retrieve the users associated with an organization that is part of a project.
    Supports pagination and role filtering.
    """
    # Count the total number of users in the organization for the specific project
    count_query = select(func.count()).select_from(ProjectMember).join(OrganizationMember, OrganizationMember.user_id == ProjectMember.user_id) \
        .join(ProjectOrganization, ProjectOrganization.organization_id == OrganizationMember.organization_id) \
        .where(ProjectMember.project_id == project_id) \
        .where(ProjectOrganization.project_id == project_id) \
        .where(OrganizationMember.organization_id == organization_id)

    # Apply role filter if provided
    if role:
        count_query = count_query.where(OrganizationMember.role == role)

    count = session.exec(count_query).one()

    #Noramlize negative values to page 1
    page = max(page, 1)
    # Pagination setup
    offset = (page - 1) * page_size

    # Query users associated with the organization for the project, including the necessary user fields
    stmt = select(
        User.id.label("user_id"),
        User.full_name.label("user_name"),
        User.email.label("email"),
        User.phone_number.label("phone_number"),
        User.country_code.label("country_code"),
        User.role.label("role"),
        User.is_verified.label("is_verified"),
        OrganizationMember.role.label("org_member_role"),
        OrganizationMember.specialization.label("specialization"),
        Organization.id.label("organization_id"),
        Organization.name.label("organization_name"),
        OrganizationMember.joined_at.label("joined_at")
    ).select_from(ProjectMember).join(OrganizationMember, OrganizationMember.user_id == ProjectMember.user_id) \
        .join(User, User.id == ProjectMember.user_id) \
        .join(ProjectOrganization, ProjectOrganization.organization_id == OrganizationMember.organization_id) \
        .join(Organization, Organization.id == ProjectOrganization.organization_id)\
        .where(ProjectMember.project_id == project_id) \
        .where(ProjectOrganization.project_id == project_id) \
        .where(OrganizationMember.organization_id == organization_id) \
        .offset(offset).limit(page_size)

    # Apply role filter if provided
    if role:
        stmt = stmt.where(OrganizationMember.role == role)

    # Execute the query and unpack the results
    users = session.exec(stmt).all()

    # Process the data into the required structure
    user_data = [
        {
            "user_id": user.user_id,
            "user_name": user.user_name,
            "email": user.email,
            "phone_number": user.phone_number,
            "country_code": user.country_code,
            "role": user.role,
            "is_verified": user.is_verified,
            "org_member_role": user.org_member_role,
            "specialization": user.specialization,
            "organization_id": user.organization_id,
            "organization_name": user.organization_name,
            "joined_at": user.joined_at
        }
        for user in users
    ]

    # Pagination calculations
    total_pages = max(ceil(count / page_size), 1) if count else 0

    # --- prev/next logic ---
    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

    # prev_page_num = page - 1 if page > 1 else None
    # next_page_num = page + 1 if page < total_pages else None

    # Build URLs for prev/next pages
    prev_page = build_url(
        request=request,
        endpoint_func_name="list_users_of_organization_in_project",
        path_params={"project_id": project_id, "organization_id": organization_id},
        query_params={"page": prev_page_num, "page_size": page_size}
    ) if prev_page_num else None

    next_page = build_url(
        request=request,
        endpoint_func_name="list_users_of_organization_in_project",
        path_params={"project_id": project_id, "organization_id": organization_id},
        query_params={"page": next_page_num, "page_size": page_size}
    ) if next_page_num else None

    return {
        "data": user_data,
        "count": count,
        "page": page,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page
    }

# def create_item(*, session: Session, item_in: ItemCreate, owner_id: uuid.UUID) -> Item:
#     db_item = Item.model_validate(item_in, update={"owner_id": owner_id})
#     session.add(db_item)
#     session.commit()
#     session.refresh(db_item)
#     return db_item
