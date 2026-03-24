from app.models.document import Document
from sqlmodel import Session, select, func,insert, or_
from sqlalchemy.dialects.postgresql import insert as pg_insert
import uuid
from app.models.user import User
from app.models.document import DocumentTransmittal
from app.models.document import Document, DocumentVersion, DocSequenceCounter, DocumentAccessGrant
from app.core.enums.document import DocumentPermission, DocumentState
from app.core.enums.access_control import SubjectType, ResourceType
from app.schema.document import DocumentTransmittalResponse
from app.models.organization import OrganizationMember
from app.models.project import ProjectMember
from uuid import UUID
from typing import Optional, Any
from app.utils import build_url, get_prev_next_page_num
from math import ceil
from fastapi import Request, HTTPException, status
from sqlalchemy import desc
from app.core.enums.user import UserRole
from app.core.enums.common import UploadStatus
from app.core.enums.access_control import VisibilityScope
# from app.utils import s

def get_documents_by_user(
    *,
    session: Session,
    user_id: uuid.UUID,
    request: Request,
    project_id: Optional[uuid.UUID] = None,
    page: Optional[int] = 1,
    page_size: Optional[int] = 10
) -> dict[str, Any]:
    """
    Returns documents uploaded by a specific user with pagination.
    """
    # 1. Count Total
    count_query = select(func.count(Document.id)).where(
        Document.user_id == user_id,
        Document.is_deleted == False
    )
    if project_id:
        count_query = count_query.where(Document.project_id == project_id)
    
    count = session.exec(count_query).one()

    # --- sanitize inputs ---
    page = max(page or 1, 1)
    page_size = min(max(page_size or 10, 1), 100)
    offset = (page - 1) * page_size
    total_pages = max(ceil(count / page_size), 1) if count else 0

    # 2. Handle empty results or out of range
    if count == 0:
        return {
            "data": [], "count": 0, "page": 1, "page_size": page_size,
            "total_pages": 0, "prev_page": None, "next_page": None
        }

    if page > total_pages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Page {page} is out of range.",
        )

    # 3. Main Query
    stmt = select(Document).where(
        Document.user_id == user_id,
        Document.is_deleted == False
    )
    if project_id:
        stmt = stmt.where(Document.project_id == project_id)
    
    # Apply ordering and pagination
    stmt = stmt.order_by(Document.created_at.desc()).offset(offset).limit(page_size)
    results = session.exec(stmt).all()

    # 4. Unpack into dictionaries (matching your style)
    document_data = [
        {
            "id": doc.id,
            "reference_number": doc.reference_number,
            "document_title": doc.name,
            "file_name": doc.file_name,
            "status": doc.status,
            "thumbnail_url": doc.thumbnail_url,
            "created_at": doc.created_at,
            "document_type": doc.document_type,
            "project_id": doc.project_id
        }
        for doc in results
    ]

    # 5. Prev/Next URL Logic
    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

    # Note: 'get_my_documents' matches the endpoint name in the router below
    prev_page = build_url(
        request=request,
        endpoint_func_name="get_my_documents",
        query_params={"page": prev_page_num, "page_size": page_size, "project_id": project_id}
    ) if prev_page_num else None

    next_page = build_url(
        request=request,
        endpoint_func_name="get_my_documents",
        query_params={"page": next_page_num, "page_size": page_size, "project_id": project_id}
    ) if next_page_num else None

    return {
        "data": document_data,
        "count": count,
        "page": page,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page
    }

def get_document_by_id(*, session: Session, document_id: uuid.UUID, project_id: uuid.UUID, user: User | None = None) -> Document:
    if user is None:
        return session.exec(
            select(Document).where(
                Document.id == document_id, 
                Document.is_deleted == False,
                Document.project_id == project_id,
            )
        ).first()
    
    return session.exec(
            select(Document).where(
                Document.id == document_id, 
                Document.is_deleted == False, 
                Document.project_id == project_id,
            )
        ).first()

def get_document_by_doc_id(*, session: Session, document_id: uuid.UUID) ->Document:
    return session.exec(
        select(Document).where(
            Document.id == document_id,
            Document.is_deleted == False,
        )
    ).first()

def get_documents_transmitted_to_user(
    session: Session,
    receiving_controller_id: UUID,
    receiver_organization_id: UUID,
    project_id: UUID,
    # permission: DocumentPermission,
    page: int = 1,
    page_size: int = 10
) -> list[DocumentTransmittalResponse]:
    """
    Fetch documents transmitted to the user with a specific permission.
    Pagination is supported with `page` and `page_size`.
    """
    offset = (page - 1) * page_size

    # Query to get transmitted documents that match the permission
    stmt = select(
            User.full_name.label("username"),
            DocumentTransmittal.receiving_controller_id.label("receiver_id"),
            DocumentTransmittal.document_id.label("document_id"),
            Document.thumbnail_url.label("thumbnail_url"),
            Document.reference_number.label("document_reference_number"),
            Document.created_at.label("created_at"),
            Document.updated_at.label("updated_at"),
        ).select_from(Document).join(DocumentTransmittal, Document.id == DocumentTransmittal.document_id) \
            .join(User, receiving_controller_id == User.id) \
            .where(
                DocumentTransmittal.receiver_organization_id == receiver_organization_id,
                DocumentTransmittal.receiving_controller_id == receiving_controller_id,
                Document.project_id == project_id
            ).offset(offset).limit(page_size)


    #   statement = (
    #     select(
    #     Project.name.label("project_name"),
    #     User.full_name.label("user_name"),
    #     User.id.label("user_id"),
    #     Organization.name.label("organization_name"),
    #     ProjectMember.role,
    #     ProjectMember.accepted_at
    # ).select_from(Project).join(ProjectMember, Project.id==ProjectMember.project_id)
    # .join(User, ProjectMember.user_id == User.id)
    # .join(Organization, ProjectMember.organization_id == Organization.id)
    # .where(Project.id == project_id)
    # .where(Project.user_id == current_user.id)
    # )
    result = session.exec(stmt).all()

    # Convert to response model
    return [
        DocumentTransmittalResponse(
            username = doc.username,
            receiving_controller_id=doc.receiver_id,
            document_id=doc.document_id,
            thumbnail_url=doc.thumbnail_url,
            reference_number=doc.document_reference_number,
            created_at=doc.created_at,
            updated_at=doc.updated_at

            # receiver_organization_id=doc.receiver_organization_id,
            # document_type=doc.document.document_type,
            # file_name=doc.document.file_name,
            # content_type=doc.document.content_type,
            # status=doc.document.status,
            # permission=doc.permission,
            # transmitted_by_user_id=doc.transmitted_by_user_id,
          
        )
        for doc in result
    ]

def get_next_document_version_number(*, session, document_id: uuid.UUID) -> int:
    session.exec(
        select(Document.id)
        .where(Document.id == document_id)
        .with_for_update()
    ).one()

    max_stmt = (
        select(func.coalesce(func.max(DocumentVersion.version), 0))
        .where(DocumentVersion.document_id == document_id)
    )

    current_max = session.exec(max_stmt).one()
    return int(current_max) + 1


def allocate_next_sequence(db: Session, project_id: str, doc_type: str) -> str:
    """
    Returns next sequence as zero-padded string: '000000001', '000000002', ...
    Safe under concurrency (Postgres).
    """

    # Ensure counter row exists (upsert)
    stmt = pg_insert(DocSequenceCounter).values(
        project_id=project_id,
        doc_type=doc_type,
        last_value=0,
    ).on_conflict_do_nothing(
        index_elements=["project_id", "doc_type"]
    )
    db.exec(stmt)

    counter = db.exec(
        select(DocSequenceCounter)
        .where(DocSequenceCounter.project_id == project_id, DocSequenceCounter.doc_type == doc_type)
        .with_for_update()
    ).one()

    counter.last_value += 1
    db.add(counter)
    next_val = counter.last_value

    return f"{next_val:09d}"

#==================================
# ACCESS CHECKS
#==================================
def has_transmittal_view(session: Session, transmittal_id: uuid.UUID, user: User, user_org_id: uuid.UUID, user_dept_id: Optional[uuid.UUID]) -> bool:
    grants = session.exec(
        select(DocumentAccessGrant).where(
            DocumentAccessGrant.resource_type == ResourceType.TRANSMITTAL,
            DocumentAccessGrant.resource_id == transmittal_id,
            DocumentAccessGrant.can_view == True
        )
    ).all()

    for g in grants:
        if g.subject_type == SubjectType.USER and g.subject_id == user.id:
            return True
        if g.subject_type == SubjectType.DEPARTMENT and user_dept_id and g.subject_id == user_dept_id:
            return True
    return False

def has_transmittal_edit(session: Session, transmittal: DocumentTransmittal, user: User) -> bool:
    if transmittal.edit_locked:
        return False
    g = session.exec(
        select(DocumentAccessGrant).where(
            DocumentAccessGrant.resource_type == ResourceType.TRANSMITTAL,
            DocumentAccessGrant.resource_id == transmittal.id,
            DocumentAccessGrant.subject_type == SubjectType.USER,
            DocumentAccessGrant.subject_id == user.id,
            DocumentAccessGrant.can_edit == True
        )
    ).first()
    return g is not None


def get_document_versions(
    *,
    session: Session,
    document_id: uuid.UUID,
    request: Request,
    page: Optional[int] = 1,
    page_size: Optional[int] = 10
) -> dict[str, Any]:
    """
    Returns all versions of a specific document, ordered from latest to first.
    """
    # 1. Count Total Versions
    count_query = select(func.count(DocumentVersion.id)).where(
        DocumentVersion.document_id == document_id,
        DocumentVersion.is_deleted == False
    )
    count = session.exec(count_query).one()

    # --- sanitize inputs ---
    page = max(page or 1, 1)
    page_size = min(max(page_size or 10, 1), 100)
    offset = (page - 1) * page_size
    total_pages = max(ceil(count / page_size), 1) if count else 0

    if count == 0:
        return {
            "data": [], "count": 0, "page": 1, "page_size": page_size,
            "total_pages": 0, "prev_page": None, "next_page": None
        }

    # 2. Fetch Versions (Ordered by version number descending)
    stmt = select(DocumentVersion).where(
        DocumentVersion.document_id == document_id,
        DocumentVersion.is_deleted == False
    ).order_by(desc(DocumentVersion.version)).offset(offset).limit(page_size)
    
    results = session.exec(stmt).all()

    # 3. Unpack into dictionaries
    version_data = [
        {
            "version_id": v.id,
            "version_number": v.version,
            "version_code": v.version_code,
            "file_name": v.file_name,
            "document_state": v.document_state.name if hasattr(v.document_state, "name") else v.document_state,
            "review_code": v.review_code,
            "is_current": v.is_current,
            "uploaded_by": v.uploaded_by_user_id,
            "created_at": v.created_at,
            # "doc_url": v.s3_key
        }
        for v in results
    ]

    # 4. Prev/Next URL Logic
    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)

    prev_page = build_url(
        request=request,
        endpoint_func_name="get_document_history",
        path_params={"document_id": document_id},
        query_params={"page": prev_page_num, "page_size": page_size}
    ) if prev_page_num else None

    next_page = build_url(
        request=request,
        endpoint_func_name="get_document_history",
        path_params={"document_id": document_id},
        query_params={"page": next_page_num, "page_size": page_size}
    ) if next_page_num else None

    return {
        "data": version_data,
        "count": count,
        "page": page,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page
    }


from app.core.enums.document import DocumentTransmissionRole
def get_transmitted_document_versions(
    *,
    session: Session,
    current_user: User,
    document_id: uuid.UUID,
    user_org_id: uuid.UUID,
    filter_type: DocumentTransmissionRole,
    request: Request,
    page: int = 1,
    page_size: int = 10
) -> dict[str, Any]:
    """
    Returns versions of a document based on transmittal direction relative to user's org.
    """
    # 1. Base Query: Start with the core selection
    stmt = select(DocumentVersion).join(
        DocumentTransmittal, 
        DocumentVersion.id == DocumentTransmittal.document_version_id
    ).where(
        DocumentVersion.document_id == document_id,
        DocumentVersion.is_deleted == False
    )

    # 2. Apply Directional Filtering (Cleaned up redundant logic)
    if filter_type == DocumentTransmissionRole.RECEIVER:
        stmt = stmt.where(DocumentTransmittal.receiving_controller_id == current_user.id)
    elif filter_type == DocumentTransmissionRole.SENDER:
        stmt = stmt.where(DocumentTransmittal.transmitted_by_user_id == current_user.id)
    else: # DocumentTransmissionRole.BOTH
        stmt = stmt.where(
            or_(
                DocumentTransmittal.receiving_controller_id == current_user.id,
                DocumentTransmittal.transmitted_by_user_id == current_user.id
            )
        )

    # Apply distinct to avoid duplicates if a version was transmitted multiple times
    stmt = stmt.distinct()

    # 3. Count Total (Subquery is essential when using distinct/joins)
    count_stmt = select(func.count()).select_from(stmt.subquery())
    count = session.exec(count_stmt).one()

    # --- Pagination Math ---
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)
    offset = (page - 1) * page_size
    total_pages = max(ceil(count / page_size), 1) if count else 0

    if count == 0:
        return {
            "data": [], "count": 0, "page": 1, "total_pages": 0, 
            "prev_page": None, "next_page": None
        }

    # 4. Fetch Paginated Results
    # Order by version descending (Latest first)
    stmt = stmt.order_by(desc(DocumentVersion.version)).offset(offset).limit(page_size)
    results = session.exec(stmt).all()

    # 5. Unpack for response
    data = [
        {
            "version_id": v.id,
            "version_number": v.version,
            "version_code": v.version_code,
            "file_name": v.file_name,
            "document_state": v.document_state.value if hasattr(v.document_state, "value") else v.document_state,
            "created_at": v.created_at,
            "is_current": v.is_current,
        }
        for v in results
    ]

    # --- Navigation Logic ---
    prev_num, next_num = get_prev_next_page_num(page=page, total_pages=total_pages)
    
    # Ensure filter_type is passed as a string value in the URL
    query_params = {"page_size": page_size, "filter_type": filter_type.value}
    
    return {
        "data": data,
        "count": count,
        "page": page,
        "total_pages": total_pages,
        "prev_page": build_url(request, "get_document_history", {"document_id": document_id}, {**query_params, "page": prev_num}) if prev_num else None,
        "next_page": build_url(request, "get_document_history", {"document_id": document_id}, {**query_params, "page": next_num}) if next_num else None,
    }


def create_new_document_version(
    *,
    session: Session,
    document_id: uuid.UUID,
    file_name: str,
    s3_bucket: str,
    s3_key: str,
    content_type: str,
    uploaded_by: uuid.UUID,
    version_code: str,
    document_state: DocumentState = DocumentState.IFR
) -> DocumentVersion:
    # 1. Find the highest current version number for this document
    statement = select(func.max(DocumentVersion.version)).where(DocumentVersion.document_id == document_id)
    max_version = session.exec(statement).first() or 0
    new_version_number = max_version + 1

    # 2. Mark all old versions as not current
    old_versions_statement = select(DocumentVersion).where(
        DocumentVersion.document_id == document_id, 
        DocumentVersion.is_current == True
    )
    old_versions = session.exec(old_versions_statement).all()
    for old_v in old_versions:
        old_v.is_current = False
        session.add(old_v)

    # 3. Create the new version record
    new_version = DocumentVersion(
        document_id=document_id,
        file_name=file_name,
        content_type=content_type,
        s3_bucket=s3_bucket,
        s3_key=s3_key,
        uploaded_by_user_id=uploaded_by,
        version=new_version_number,
        version_code=version_code,
        document_state=document_state,
        is_current=True,
    )
    
    # 4. Update the parent Document's "current" metadata for quick lookup
    document = session.get(Document, document_id)
    if document:
        document.current_version_code = version_code
        document.current_document_state = document_state
        session.add(document)

    session.add(new_version)
    session.commit()
    session.refresh(new_version)
    return new_version

def get_document_version_by_id(*, session: Session, version_id: uuid.UUID) ->DocumentVersion:
    return session.exec(
        select(DocumentVersion).where(
            DocumentVersion.id == version_id,
            Document.is_deleted == False,
        )
    ).first()


def get_users_with_document_access(
    session: Session, 
    version_id: uuid.UUID,
    organization_id: uuid.UUID,
    current_user: User
) -> list[User]:
    """
    Returns all users who have an active access grant to the 
    document associated with a specific version.
    """
    # 1. Get the document_id from the version_id
    # 2. Join AccessGrants to Users
    # 3. Filter for active grants
    statement = (
        select(User)
        .join(DocumentAccessGrant, User.id == DocumentAccessGrant.receiver_id)
        .join(Document, DocumentAccessGrant.document_id == Document.id)
        .join(DocumentVersion, Document.id == DocumentVersion.document_id)
        .join(OrganizationMember, User.id == OrganizationMember.user_id)
        .where(
            DocumentVersion.id == version_id,
            DocumentAccessGrant.is_active == True,
            DocumentAccessGrant.revoked_at == None,
            OrganizationMember.organization_id == organization_id,
            User.id != current_user.id
        )
    )

    # Logic: If requester is NOT a director, hide Admins
    if current_user.role != UserRole.DIRECTOR:
        statement = statement.where(User.role != UserRole.ADMIN)
    
    return session.exec(statement.distinct()).all()


def handover_with_transmittal(
    session: Session,
    version_id: UUID,
    document_id: UUID,
    sender_id: UUID,
    receiver_id: UUID,
    sender_org_id: UUID,
    receiver_org_id: UUID,
    permission: DocumentPermission = DocumentPermission.UPDATE
) -> DocumentTransmittal:
    # 1. Downgrade Sender access to VIEW only
    sender_grant = session.exec(
        select(DocumentAccessGrant).where(
            DocumentAccessGrant.document_id == document_id,
            DocumentAccessGrant.receiver_id == sender_id,
            DocumentAccessGrant.is_active == True
        )
    ).first()
    
    if sender_grant:
        sender_grant.can_edit = False
        sender_grant.permission = DocumentPermission.VIEW
        session.add(sender_grant)

    # 2. Grant/Update Receiver access
    receiver_grant = session.exec(
        select(DocumentAccessGrant).where(
            DocumentAccessGrant.document_id == document_id,
            DocumentAccessGrant.receiver_id == receiver_id
        )
    ).first()

    if receiver_grant:
        receiver_grant.can_edit = True
        receiver_grant.is_active = True
        receiver_grant.revoked_at = None
    else:
        receiver_grant = DocumentAccessGrant(
            document_id=document_id,
            receiver_id=receiver_id,
            receiver_organization_id=receiver_org_id,
            sender_id=sender_id,
            sender_organization_id=sender_org_id,
            permission=permission,
            can_edit=True
        )
    session.add(receiver_grant)

    # 3. Create the Transmittal record
    transmittal = DocumentTransmittal(
        document_version_id=version_id,
        sender_organization_id=sender_org_id,
        receiver_organization_id=receiver_org_id,
        receiving_controller_id=receiver_id,
        transmitted_by_user_id=sender_id,
        status=UploadStatus.COMPLETED,  # Or set to IN_PROGRESS if workflow requires
        permission=permission,
        visibility_scope=VisibilityScope.INDIVIDUAL, # Default from your model
        edit_locked=False
    )
    session.add(transmittal)
    
    session.commit()
    session.refresh(transmittal)
    return transmittal

# def get_admins_for_handover(session: Session, sender_org_id: UUID, receiver_org_id: UUID) -> list[str]:
#     """Retrieves emails of all users with ADMIN role in both participating organizations."""
#     statement = (
#         select(User.email)
#         .join(OrganizationMember, User.id == OrganizationMember.user_id)
#         .where(
#             OrganizationMember.organization_id.in_([sender_org_id, receiver_org_id]),
#             User.role == UserRole.ADMIN
#         )
#     )
#     return session.exec(statement).all()

def get_project_admins_for_handover(
    session: Session, 
    project_id: UUID, 
    # sender_org_id: UUID, 
    # receiver_org_id: UUID
) -> list[str]:
    """
    Retrieves emails of users who are:
    1. Members of the specific project
    2. Have the ADMIN role in that project
    3. Belong to either the sender or receiver organization
    """
    statement = (
        select(User.email)
        .join(ProjectMember, User.id == ProjectMember.user_id)
        .where(
            ProjectMember.project_id == project_id,
            ProjectMember.role == UserRole.ADMIN,
            # ProjectMember.organization_id.in_([sender_org_id, receiver_org_id]),
            ProjectMember.is_active == True
        )
    )
    # Using .distinct() to avoid duplicate emails if a user 
    # somehow has multiple entries
    return session.exec(statement.distinct()).all()