from __future__ import annotations

from typing import Any, Optional

from sqlalchemy import func, distinct, literal_column
from sqlmodel import Session, select
from datetime import date, datetime, timezone, timedelta

from sqlmodel import Session, select, func

from app.core.security import get_password_hash, verify_password
from app.models.project import Project, ProjectMember, ProjectInvite, ProjectOrganization
from app.schema.project import ProjectType, ProjectBase, ProjectCreate, ProjectInviteCreate
from app.models.user import User
from app.core.enums.user import UserRole
from app.models.organization import OrganizationMember
from fastapi import Request, HTTPException, status
from math import ceil
from app.utils import get_prev_next_page_num, build_url
from app.core.constants import PAGE_LIMIT
from app.models.organization import Organization
from sqlalchemy import cast, literal
from sqlalchemy.dialects.postgresql import JSONB
import uuid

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

def attach_org_to_project(*, session: Session, project_id:uuid.UUID, organization_id: uuid.UUID, current_user: User) -> ProjectOrganization:
    project = session.exec(select(Project).where(Project.id == project_id, Project.is_deleted == False)).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # cehck if the organization exista and is created by the user
    org = session.exec(select(Organization).where(Organization.id == organization_id, Organization.is_deleted == False, Organization.user_id==current_user.id)).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    existing = session.exec(
        select(ProjectOrganization).where(
            ProjectOrganization.project_id == project_id,
            ProjectOrganization.organization_id == organization_id,
            ProjectOrganization.added_by_user_id == current_user.id,
        )
    ).first()

    if existing and existing.is_active:
        return existing
    
    if existing and not existing.is_active:
        existing.is_active = True
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing

    project_org = ProjectOrganization(
        project_id=project_id,
        organization_id=organization_id,
        added_by_user_id=current_user.id,
        is_active=True,
    )
    session.add(project_org)
    session.commit()
    session.refresh(project_org)
    return project_org

def get_project_org(
    *, session: Session, project_id: uuid.UUID,
    organization_id: uuid.UUID, current_user: User
)->ProjectOrganization:
    return session.exec(
        select(ProjectOrganization).where(ProjectOrganization.project_id==project_id, 
                                          ProjectOrganization.organization_id==organization_id,
                                          ProjectOrganization.added_by_user_id==current_user.id
                                          )).first()

def get_project_members(
    *, session: Session, project_id: uuid.UUID, current_user: User
)->Any:
    statement = (
        select(
        Project.name.label("project_name"),
        User.full_name.label("user_name"),
        User.id.label("user_id"),
        User.email.label("email"),
        Organization.name.label("organization_name"),
        ProjectMember.role,
        ProjectMember.accepted_at
    ).select_from(Project).join(ProjectMember, Project.id==ProjectMember.project_id)
    .join(User, ProjectMember.user_id == User.id)
    .join(Organization, ProjectMember.organization_id == Organization.id)
    .where(Project.id == project_id)
    .where(Project.user_id == current_user.id)
    )

    results = session.exec(statement).all()

    if not results:
        return None
    
    return {
        "project_name": results[0].project_name,
        "members":[
            {
            "name": row.user_name,
            "user_id": row.user_id,
            "email": row.email,
            "organization_name": row.organization_name,
            "project_role": row.role,
            "joined_at": row.accepted_at
            } for row in results
        ]
    }
   

def get_organizations_of_project(
    *,
    request: Request,
    session: Session,
    project_id: uuid.UUID,
    page: Optional[int],
    page_size: Optional[int],
    # only_active: bool = True,
    current_user: User
) -> dict[str, Any]:
    
    filters = [ProjectOrganization.project_id==project_id, ProjectOrganization.added_by_user_id==current_user.id]
    # if only_active:
    #     filters.append(ProjectOrganization.is_active == True)

    count_statement = select(func.count()).select_from(ProjectOrganization).where(*filters)
    count = session.exec(count_statement).one()

    # no pagination mode
    if page is None and page_size is None:
        stmt = select(ProjectOrganization).where(*filters)
        rows = session.exec(stmt).all()
        return {
            "count": count,
            "data": rows,
            "total_pages": None,
            "page": None,
            "page_size": None,
            "next_page": None,
            "prev_page": None,
        }

    page = max(page or 1, 1)
    page_size = min(max(page_size or PAGE_LIMIT, 1), PAGE_LIMIT)
    offset = (page - 1) * page_size

    total_pages = ceil(count / page_size) if count else 0

    # out-of-range handling
    if count == 0:
        if page != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Page {page} is out of range. There are no results.",
            )
        return {
            "data": [],
            "count": 0,
            "page": 1,
            "page_size": page_size,
            "total_pages": 0,
            "prev_page": None,
            "next_page": None,
        }

    if page > total_pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Page {page} is out of range.",
        )

    stmt = (
        select(ProjectOrganization)
        .where(*filters)
        .offset(offset)
        .limit(page_size)
    )
    rows = session.exec(stmt).all()

    # prev/next urls
    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

    prev_page = (
        build_url(
            request=request,
            endpoint_func_name="list_organizations_of_project", 
            path_params={"project_id": project_id},
            query_params={
                "page": prev_page_num,
                "page_size": page_size,
                },
            )
        if prev_page_num
        else None
    )

    next_page = (
        build_url(
            request=request,
            endpoint_func_name="list_organizations_of_project",
            path_params={"project_id": project_id},
            query_params={
                "page": next_page_num,
                "page_size": page_size,
            },
        )
        if next_page_num
        else None
    )

    return {
        "data": rows,
        "count": count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page,
    } 

def get_project_by_number(*, session: Session, project_number: str, user: User)->Project:
    statement = select(Project).where(Project.project_number == project_number, Project.user_id == user.id)
    project = session.exec(statement).first()
    return project

def create_project(*, session: Session, project_in: ProjectCreate, project_number: str, user: User) -> Project:
    project = Project(**project_in.model_dump(), user_id = user.id, project_number=project_number)
    session.add(project)
    session.commit()
    session.refresh(project)
    return project

# def get_projects(*, request: Request, session: Session, user: User, page: Optional[int], page_size:Optional[int]) -> dict[str, Any]:
#     count_statement = select(func.count()).select_from(Project).where(Project.user_id==user.id)
#     count = session.exec(count_statement).one()

#     if page is None and page_size is None:
#         stmt = select(Project).where(Project.user_id==user.id)
#         rows = session.exec(stmt).all()

#         return {
#             "count": count,
#             "data": rows,
#             "total_pages": None,
#             "page": None,
#             "next_page": None,
#             "prev_page": None
#         }

#     # --- sanitize inputs ---
#     page = max(page, 1)
#     page_size = min(max(page_size or PAGE_LIMIT, 1), PAGE_LIMIT) # Defaults to page_size if it none and avoids negative value
#     offset = (page - 1) * page_size

#     total_pages = max(ceil(count / page_size), 1) if count else 0

#     if count == 0:
#         # only page=1 is acceptable
#         if page != 1:
#             raise HTTPException(
#                 status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
#                 detail=f"Page {page} is out of range. There are no results.",
#             )
#         # page=1 is fine; return empty set
#         return {
#             "data": [],
#             "count": 0,
#             "page": 1,
#             "page_size": page_size,
#             "total_pages": 0,
#             "prev_page": None,
#             "next_page": None,
#         }

#     if page > total_pages:
#         raise HTTPException(
#             status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
#             detail=f"Page {page} is out of range.",
#         )


#     statement = select(Project).where(Project.user_id==user.id).offset(offset).limit(page_size)
#     projects = session.exec(statement).all()

#     # --- prev/next logic ---
#     prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

#     prev_page = build_url(
#         request=request,
#         endpoint_func_name="read_projects",
#         query_params={"page": prev_page_num, "page_size": page_size}
#         ) if prev_page_num else None
    
#     next_page = build_url(
#         request=request,
#         endpoint_func_name="read_projects",
#         query_params={"page": next_page_num, "page_size": page_size}
#         ) if next_page_num else None

#     return {
#         "data": projects, "count": count, "page": page,
#         "total_pages": total_pages, "prev_page": prev_page, "next_page": next_page
#         }



# models: Project, ProjectMember, ProjectOrganization, Organization
# helpers: build_url, get_prev_next_page_num, PAGE_LIMIT


def get_projects_with_organizations(
    *,
    request,
    session: Session,
    user,
    page: Optional[int] = None,
    page_size: Optional[int] = None,
) -> dict[str, Any]:
    # Count DISTINCT projects for this user
    count_stmt = (
        select(func.count(distinct(Project.id)))
        .select_from(ProjectMember)
        .join(Project, Project.id == ProjectMember.project_id)
        .where(ProjectMember.user_id == user.id)
    )
    count = session.exec(count_stmt).one()

    empty_orgs = literal_column("'[]'::jsonb")  # ✅ correct empty jsonb array

    # ----------------------------
    # NO PAGINATION (return all)
    # ----------------------------
    if page is None and page_size is None:
        # DISTINCT is important because ProjectMember can have multiple rows per project
        projects_subq = (
            select(
                Project.id.label("project_id"),
                Project.name.label("project_name"),
                Project.project_number.label("project_number"),
                Project.project_type.label("project_type"),
                Project.address.label("address"),
                Project.start_date.label("start_date"),
                Project.end_date.label("end_date"),
                Project.project_value.label("project_value"),
                Project.currency.label("currency"),
                Project.created_at.label("created_at"),
                Project.updated_at.label("updated_at"),
            )
            .select_from(ProjectMember)
            .join(Project, Project.id == ProjectMember.project_id)
            .where(ProjectMember.user_id == user.id)
            .distinct(Project.id)
            .order_by(Project.id, Project.created_at.desc())
            .subquery()
        )

        stmt = (
            select(
                projects_subq.c.project_id,
                projects_subq.c.project_name,
                projects_subq.c.project_number,
                projects_subq.c.project_type,
                projects_subq.c.address,
                projects_subq.c.start_date,
                projects_subq.c.end_date,
                projects_subq.c.project_value,
                projects_subq.c.currency,
                projects_subq.c.created_at,
                projects_subq.c.updated_at,
                func.coalesce(
                    func.jsonb_agg(
                        func.jsonb_build_object(
                            "organization_id", Organization.id,
                            "organization_name", Organization.name,
                            "organization_email", Organization.organization_email,
                            "organization_country", Organization.country,
                            "organization_address", Organization.address,
                            "is_active", ProjectOrganization.is_active,
                            "is_deleted", ProjectOrganization.is_deleted,
                            "created_at", ProjectOrganization.created_at,
                            "updated_at", ProjectOrganization.updated_at,
                        )
                    ).filter(Organization.id.isnot(None)),
                    empty_orgs,
                ).label("organizations"),
            )
            .select_from(projects_subq)
            .outerjoin(ProjectOrganization, ProjectOrganization.project_id == projects_subq.c.project_id)
            .outerjoin(Organization, Organization.id == ProjectOrganization.organization_id)
            .group_by(
                projects_subq.c.project_id,
                projects_subq.c.project_name,
                projects_subq.c.project_number,
                projects_subq.c.project_type,
                projects_subq.c.address,
                projects_subq.c.start_date,
                projects_subq.c.end_date,
                projects_subq.c.project_value,
                projects_subq.c.currency,
                projects_subq.c.created_at,
                projects_subq.c.updated_at,
            )
        )

        rows = session.exec(stmt).all()

        data = [
            {
                "project_id": r.project_id,
                "project_name": r.project_name,
                "project_number": r.project_number,
                "project_type": r.project_type,
                "address": r.address,
                "start_date": r.start_date,
                "end_date": r.end_date,
                "project_value": r.project_value,
                "currency": r.currency,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
                "organizations": r.organizations,
            }
            for r in rows
        ]

        return {
            "count": count,
            "data": data,
            "total_pages": None,
            "page": None,
            "prev_page": None,
            "next_page": None,
        }

    # ----------------------------
    # PAGINATION
    # ----------------------------
    page = max(page or 1, 1)
    page_size = min(max(page_size or PAGE_LIMIT, 1), PAGE_LIMIT)
    offset = (page - 1) * page_size

    total_pages = max(ceil(count / page_size), 1) if count else 0

    if count == 0:
        if page != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Page {page} is out of range. There are no results.",
            )
        return {
            "data": [],
            "count": 0,
            "page": 1,
            "page_size": page_size,
            "total_pages": 0,
            "prev_page": None,
            "next_page": None,
        }

    if page > total_pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Page {page} is out of range.",
        )

    # Paginate projects FIRST
    projects_subq = (
        select(
            Project.id.label("project_id"),
            Project.name.label("project_name"),
            Project.project_number.label("project_number"),
            Project.project_type.label("project_type"),
            Project.address.label("address"),
            Project.start_date.label("start_date"),
            Project.end_date.label("end_date"),
            Project.project_value.label("project_value"),
            Project.currency.label("currency"),
            Project.created_at.label("created_at"),
            Project.updated_at.label("updated_at"),
        )
        .select_from(ProjectMember)
        .join(Project, Project.id == ProjectMember.project_id)
        .where(ProjectMember.user_id == user.id)
        .distinct(Project.id)
        .order_by(Project.id, Project.created_at.desc())
        .offset(offset)
        .limit(page_size)
        .subquery()
    )

    stmt = (
        select(
            projects_subq.c.project_id,
            projects_subq.c.project_name,
            projects_subq.c.project_number,
            projects_subq.c.project_type,
            projects_subq.c.address,
            projects_subq.c.start_date,
            projects_subq.c.end_date,
            projects_subq.c.project_value,
            projects_subq.c.currency,
            projects_subq.c.created_at,
            projects_subq.c.updated_at,
            func.coalesce(
                func.jsonb_agg(
                    func.jsonb_build_object(
                        "organization_id", Organization.id,
                        "organization_name", Organization.name,
                        "organization_email", Organization.organization_email,
                        "organization_country", Organization.country,
                        "organization_address", Organization.address,
                        "is_active", ProjectOrganization.is_active,
                        "is_deleted", ProjectOrganization.is_deleted,
                        "created_at", ProjectOrganization.created_at,
                        "updated_at", ProjectOrganization.updated_at,
                    )
                ).filter(Organization.id.isnot(None)),
                empty_orgs,
            ).label("organizations"),
        )
        .select_from(projects_subq)
        .outerjoin(ProjectOrganization, ProjectOrganization.project_id == projects_subq.c.project_id)
        .outerjoin(Organization, Organization.id == ProjectOrganization.organization_id)
        .group_by(
            projects_subq.c.project_id,
            projects_subq.c.project_name,
            projects_subq.c.project_number,
            projects_subq.c.project_type,
            projects_subq.c.address,
            projects_subq.c.start_date,
            projects_subq.c.end_date,
            projects_subq.c.project_value,
            projects_subq.c.currency,
            projects_subq.c.created_at,
            projects_subq.c.updated_at,
        )
    )

    rows = session.exec(stmt).all()

    data = [
        {
            "project_id": r.project_id,
            "project_name": r.project_name,
            "project_number": r.project_number,
            "project_type": r.project_type,
            "address": r.address,
            "start_date": r.start_date,
            "end_date": r.end_date,
            "project_value": r.project_value,
            "currency": r.currency,
            "created_at": r.created_at,
            "updated_at": r.updated_at,
            "organizations": r.organizations,
        }
        for r in rows
    ]

    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

    prev_page = (
        build_url(
            request=request,
            endpoint_func_name="read_projects_with_organizations",
            query_params={"page": prev_page_num, "page_size": page_size},
        )
        if prev_page_num
        else None
    )

    next_page = (
        build_url(
            request=request,
            endpoint_func_name="read_projects_with_organizations",
            query_params={"page": next_page_num, "page_size": page_size},
        )
        if next_page_num
        else None
    )

    return {
        "data": data,
        "count": count,
        "page": page,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page,
    }

def get_projects(*, request: Request, session: Session, user: User, page: Optional[int], page_size: Optional[int]) -> dict[str, Any]:
    # Count the total number of projects for the user through the ProjectMember table
    count_statement = select(func.count()).select_from(ProjectMember).join(Project).where(ProjectMember.user_id == user.id)
    count = session.exec(count_statement).one()

    if page is None and page_size is None:
        stmt = select(
            Project.id.label("project_id"),
            Project.name.label("project_name"),
            Project.project_number.label("project_number"),
            Project.project_type.label("project_type"),
            Project.address.label("address"),
            Project.start_date.label("start_date"),
            Project.end_date.label("end_date"),
            Project.project_value.label("project_value"),
            Project.currency.label("currency"),
            Project.created_at.label("created_at"),
            Project.updated_at.label("updated_at"),
            User.full_name.label("user_name"),
            User.id.label("user_id"),
            Organization.name.label("organization_name"),
            Organization.id.label("organization_id"),
            ProjectMember.role,
            ProjectMember.accepted_at
        ).select_from(ProjectMember).join(Project, Project.id == ProjectMember.project_id) \
            .join(User, ProjectMember.user_id == User.id) \
            .join(Organization, ProjectMember.organization_id == Organization.id, isouter=True) \
            .where(ProjectMember.user_id == user.id)
        
        rows = session.exec(stmt).all()

        # Unpack the data into a list of dictionaries
        projects = [
            {
                "project_id": row.project_id,
                "project_name": row.project_name,
                "project_type": row.project_type,
                "address": row.address,
                "start_date": row.start_date,
                "end_date": row.end_date,
                "project_value": row.project_value,
                "currency": row.currency,
                "created_at": row.created_at,
                "updated_at": row.updated_at,
                "user_name": row.user_name,
                "user_id": row.user_id,
                "organization_name": row.organization_name,
                "organization_id": row.organization_id,
                "role": row.role,
                "accepted_at": row.accepted_at
            }
            for row in rows
        ]

        return {
            "count": count,
            "data": projects,
            "total_pages": None,
            "page": None,
            "next_page": None,
            "prev_page": None
        }

    # --- sanitize inputs ---
    page = max(page, 1)
    page_size = min(max(page_size or PAGE_LIMIT, 1), PAGE_LIMIT)  # Defaults to page_size if it none and avoids negative value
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
            "next_page": None,
        }

    if page > total_pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Page {page} is out of range.",
        )

    # Query projects, including a JOIN with the ProjectMember, User, and Organization tables
    stmt = select(
        Project.id.label("project_id"),
        Project.name.label("project_name"),
        Project.project_number.label("project_number"),
        Project.project_type.label("project_type"),
        Project.address.label("address"),
        Project.start_date.label("start_date"),
        Project.end_date.label("end_date"),
        Project.project_value.label("project_value"),
        Project.currency.label("currency"),
        Project.created_at.label("created_at"),
        Project.updated_at.label("updated_at"),
        User.full_name.label("user_name"),
        User.id.label("user_id"),
        Organization.name.label("organization_name"),
        Organization.id.label("organization_id"),
        ProjectMember.role,
        ProjectMember.accepted_at
    ).select_from(ProjectMember).join(Project, Project.id == ProjectMember.project_id) \
        .join(User, ProjectMember.user_id == User.id) \
        .join(Organization, ProjectMember.organization_id == Organization.id, isouter=True) \
        .where(ProjectMember.user_id == user.id) \
        .offset(offset).limit(page_size)

    projects = session.exec(stmt).all()

    # Unpack the data into a list of dictionaries
    project_data = [
        {
            "project_id": project.project_id,
            "project_name": project.project_name,
            "project_type": project.project_type,
            "address": project.address,
            "start_date": project.start_date,
            "end_date": project.end_date,
            "project_value": project.project_value,
            "currency": project.currency,
            "created_at": project.created_at,
            "updated_at": project.updated_at,
            "user_name": project.user_name,
            "user_id": project.user_id,
            "organization_name": project.organization_name,
            "organization_id": project.organization_id,
            "role": project.role,
            "accepted_at": project.accepted_at
        }
        for project in projects
    ]

    # --- prev/next logic ---
    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

    prev_page = build_url(
        request=request,
        endpoint_func_name="read_projects",
        query_params={"page": prev_page_num, "page_size": page_size}
    ) if prev_page_num else None

    next_page = build_url(
        request=request,
        endpoint_func_name="read_projects",
        query_params={"page": next_page_num, "page_size": page_size}
    ) if next_page_num else None

    return {
        "data": project_data,
        "count": count,
        "page": page,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page
    }

def get_projects_with_org_count(
    *,
    request,
    session,
    user,
    page: int = 1,
    page_size: int = 10,
):
    """
    Returns projects the user belongs to (via ProjectMember) and org_count per project.
    - If page and page_size are None => return ALL projects (no pagination).
    - If pagination is used => validate range + prev/next URLs.
    - org_count returns 0 for projects with no organizations.
    """

    # Count DISTINCT projects for this user
    count_stmt = (
        select(func.count(distinct(Project.id)))
        .select_from(ProjectMember)
        .join(Project, Project.id == ProjectMember.project_id)
        .where(ProjectMember.user_id == user.id)
    )
    count = session.exec(count_stmt).one()

    # ---------------------------------------
    # No pagination => return ALL
    # ---------------------------------------
    if page is None and page_size is None:
        stmt = (
            select(
                Project.id.label("project_id"),
                Project.name.label("project_name"),
                Project.project_number.label("project_number"),
                Project.project_type.label("project_type"),
                Project.address.label("address"),
                Project.start_date.label("start_date"),
                Project.end_date.label("end_date"),
                Project.project_value.label("project_value"),
                Project.currency.label("currency"),
                Project.created_at.label("created_at"),
                Project.updated_at.label("updated_at"),
                func.coalesce(
                    func.count(distinct(ProjectOrganization.organization_id)),
                    0,
                ).label("org_count"),
            )
            .select_from(ProjectMember)
            .join(Project, Project.id == ProjectMember.project_id)
            .outerjoin(ProjectOrganization, ProjectOrganization.project_id == Project.id)
            .where(ProjectMember.user_id == user.id)
            .group_by(
                Project.id,
                Project.name,
                Project.project_number,
                Project.project_type,
                Project.address,
                Project.start_date,
                Project.end_date,
                Project.project_value,
                Project.currency,
                Project.created_at,
                Project.updated_at,
            )
            .order_by(Project.created_at.desc())
        )

        rows = session.exec(stmt).all()

        data = [
            {
                "project_id": r.project_id,
                "project_name": r.project_name,
                "project_number": r.project_number,
                "project_type": r.project_type,
                "address": r.address,
                "start_date": r.start_date,
                "end_date": r.end_date,
                "project_value": r.project_value,
                "currency": r.currency,
                "created_at": r.created_at,
                "updated_at": r.updated_at,
                "org_count": int(r.org_count or 0),
            }
            for r in rows
        ]

        return {
            "data": data,
            "count": count,
            "page": None,
            "total_pages": None,
            "prev_page": None,
            "next_page": None,
        }

    # ---------------------------------------
    # Pagination path
    # ---------------------------------------
    page = max(page or 1, 1)
    page_size = min(max(page_size or PAGE_LIMIT, 1), PAGE_LIMIT)
    offset = (page - 1) * page_size

    total_pages = max(ceil(count / page_size), 1) if count else 0

    if count == 0:
        if page != 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Page {page} is out of range. There are no results.",
            )
        return {
            "data": [],
            "count": 0,
            "page": 1,
            "page_size": page_size,
            "total_pages": 0,
            "prev_page": None,
            "next_page": None,
        }

    if page > total_pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Page {page} is out of range.",
        )

    stmt = (
        select(
            Project.id.label("project_id"),
            Project.name.label("project_name"),
            Project.project_number.label("project_number"),
            Project.project_type.label("project_type"),
            Project.address.label("address"),
            Project.start_date.label("start_date"),
            Project.end_date.label("end_date"),
            Project.project_value.label("project_value"),
            Project.currency.label("currency"),
            Project.created_at.label("created_at"),
            Project.updated_at.label("updated_at"),
            func.coalesce(
                func.count(distinct(ProjectOrganization.organization_id)),
                0,
            ).label("org_count"),
        )
        .select_from(ProjectMember)
        .join(Project, Project.id == ProjectMember.project_id)
        .outerjoin(ProjectOrganization, ProjectOrganization.project_id == Project.id)
        .where(ProjectMember.user_id == user.id)
        .group_by(
            Project.id,
            Project.name,
            Project.project_number,
            Project.project_type,
            Project.address,
            Project.start_date,
            Project.end_date,
            Project.project_value,
            Project.currency,
            Project.created_at,
            Project.updated_at,
        )
        .order_by(Project.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )

    rows = session.exec(stmt).all()

    data = [
        {
            "project_id": r.project_id,
            "project_name": r.project_name,
            "project_number": r.project_number,
            "project_type": r.project_type,
            "address": r.address,
            "start_date": r.start_date,
            "end_date": r.end_date,
            "project_value": r.project_value,
            "currency": r.currency,
            "created_at": r.created_at,
            "updated_at": r.updated_at,
            "org_count": int(r.org_count or 0),
        }
        for r in rows
    ]

    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

    # IMPORTANT: route name should match your endpoint name for this API
    prev_page = (
        build_url(
            request=request,
            endpoint_func_name="read_projects_with_organizations",
            query_params={"page": prev_page_num, "page_size": page_size},
        )
        if prev_page_num
        else None
    )

    next_page = (
        build_url(
            request=request,
            endpoint_func_name="read_projects_with_organizations",
            query_params={"page": next_page_num, "page_size": page_size},
        )
        if next_page_num
        else None
    )

    return {
        "data": data,
        "count": count,
        "page": page,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page,
    }

def get_project_by_id(*, session: Session, project_id: uuid.UUID, user: User | None = None) -> Project:
    # Get all projects in the application
    if user is None:
        return session.exec(
            select(Project).where(Project.id == project_id, Project.is_deleted == False)
        ).first()
    
    # Get all projects by an owner
    return session.exec(
            select(Project).where(Project.id == project_id, Project.is_deleted == False, Project.user_id == user.id)
        ).first()

def get_project_member(*, session: Session, project_id:uuid.UUID, user:User) -> ProjectMember:

    return session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user.id,
            ProjectMember.is_active == True
        )
    ).first()

def is_project_invite_existing(
    *,
    session: Session,
    project_id: uuid.UUID,
    invitee_email: str,
) -> ProjectInvite:
    """
    Rules:
    - If existing unused+unrevoked+unexpired invite exists => return already_sent
    - If existing unused+unrevoked but expired => revoke it and create new
    - If none => create new
    """

    # now = datetime.now(timezone.utc)
    # expires_at = now + timedelta(days=ttl_days)

    #     Fetch the most recent unused+unrevoked invite for this (project, email)
    #     Locking it to avoid race conditions when two requests happen at once.
    stmt = (
        select(ProjectInvite)
        .where(
            ProjectInvite.project_id == project_id,
            ProjectInvite.invitee_email == invitee_email,
            ProjectInvite.consumed_at.is_(None),
            ProjectInvite.revoked_at.is_(None),
        )
        .order_by(ProjectInvite.invited_at.desc())
        .limit(1)
        .with_for_update()  # Postgres/MySQL: locks the row if found
    )

    existing_invite = session.exec(stmt).first()

    return existing_invite

def get_project_invite_by_token_hash(*, session: Session, token_hash: str):
    invite = session.exec(select(ProjectInvite).where(ProjectInvite.token_hash == token_hash)).first()
    return invite

def upsert_project_member(*, session: Session, project_id, user_id, role: UserRole, invite: ProjectInvite=None, invited_by_user_id=None, accepted_at: datetime):
    existing = session.exec(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    ).first()
    if existing:
        if not existing.is_active:
            existing.is_active = True
        existing.role = role
        if existing.accepted_at is None:
            existing.accepted_at = accepted_at
        return existing

    # print("Adding as project member")
    project_member = ProjectMember(
        project_id=project_id,
        user_id=user_id,
        organization_id=invite.organization_id if invite else None,
        department_id=invite.department_id if invite else None,
        role=role,
        invited_by_user_id=invited_by_user_id,
        invited_at= invite.invited_at if invite else accepted_at,
        accepted_at=accepted_at,
        is_active=True,
    )
    session.add(project_member)
    session.commit()
    session.refresh(project_member)
    return project_member

def upsert_org_member(*, session: Session, user_id, invited_by_user_id, invite: ProjectInvite, accepted_at:datetime):
    existing = session.exec(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == invite.organization_id,
            OrganizationMember.user_id == user_id,
        )
    ).first()
    if existing:
        return existing

    new_member = OrganizationMember(
        organization_id=invite.organization_id, 
        department_id=invite.department_id,
        user_id=user_id, 
        role=invite.role,
        invited_by_user_id=invited_by_user_id,
        joined_at=accepted_at
    )
    session.add(new_member)
    return new_member

def is_program_manager(session: Session, project_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    pm = get_project_member(session, project_id, user_id)
    return bool(pm and pm.role == UserRole.DIRECTOR)



# def delete_project(*, session: Session, )
