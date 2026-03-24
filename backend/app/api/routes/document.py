from fastapi import (
    Depends, APIRouter, UploadFile,
    File, Form, HTTPException, status,
    Query, Request
)
from app.api.deps import SessionDep,CurrentUser, RedisDep
import uuid
from app.core.constants import ALLOWED_EXT, ALLOWED_MIME
from app.utils import (
    generate_document_reference, get_object_from_s3, DocumentEngine,
    stream_to_s3, notify_user
)
from app.core.config import settings
from app.models.document import (
    Document, DocumentAccessGrant, DocumentVersionStateHistory,
    DocumentViewLog
)
from app.models.project import Project
from app.models.organization import Organization, OrganizationMember
from app.core.enums.document import (
    DocumentType, DocumentPermission, DocumentState,ReviewCode,
)
from app.core.enums.common import UploadStatus
from tasks import (
 transmit_documents_task, upload_document_task, 
 send_handover_email_task, send_email_notification_task, send_bulk_admin_review_notification_task
)
from app.schema.message import Message
from app.crud import project as project_crud
from app.crud import organization as org_crud
from app.crud import user as user_crud
from app.crud import document as doc_crud
from app.schema.common import BackgroundJob
from app.schema.document import(
    DocumentTransmittalResponse, DocumentTransmissionCreate,
    DocumentViewLogCreate, DocumentViewResponse
)
from app.core.enums.user import Discipline, UserRole
from app.schema.user import UserPublic, UsersPublic
from typing import Optional
from sqlmodel import update
import os
import tempfile
from app.core.enums.access_control import VisibilityScope, ResourceType
from sqlalchemy.exc import IntegrityError
from sqlmodel import or_, desc
from app.models.notification import Notification
from app.core.constants import NOTIFICATION_REDIS_KEY


router = APIRouter(prefix="/document", tags=["Documents"])


# @router.post("/upload")
# async def upload_document_first_or_next_version(
#     session: SessionDep,
#     current_user: CurrentUser,
#     project_id: uuid.UUID = Form(...),
#     document_type: DocumentType = Form(...),
#     discipline: Discipline = Form(...),
#     department_id: uuid.UUID = Form(...),
#     # metadata, etc...
#     file: UploadFile = File(...),

#     # for first upload we can auto-sequence:
#     # auto_sequence: bool = Form(True),
#     provided_reference_number: Optional[str] = Form(None),

# ):
#     """
#     Creates the first version at upload time ✅
#     Blocks creating NEXT version until PM reviewed current version ✅
#     """

#     project = project_crud.get_project_by_id(
#         session=session,
#         project_id=project_id
#     )

#     if not project:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    
#     # Resolve org membership
#     sender_org = org_crud.get_organization_id_of_user_in_project(
#         session=session, project_id=project_id, 
#         user_id=current_user.id
#     )

#     if not sender_org:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User doesn't belong to an organization")
    
#     department = org_crud.get_department_by_id(
#         session=session,
#         organization_id=sender_org.id,
#         department_id=department_id
#     )

#     if not department:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department doesn't exist")
  

#     # Allocate reference number
#     # In your system reference_number is unique; you can embed your OWNER_NMHIRP logic here.
#     sequence = doc_crud.allocate_next_sequence(session, project_id, document_type)  # "000000001"
#     reference_number = DocumentEngine.get_doc_reference_number(
#         discipline=discipline.value,
#         doc_type=document_type.value,
#         sender_org_code=sender_org.name_code,
#         sequence=sequence
#     )
#     # else:
#     #     if not provided_reference_number:
#     #         raise HTTPException(400, "provided_reference_number required when auto_sequence=false")
#         # reference_number = provided_reference_number

#     # Check if document exists by reference_number
#     doc = session.exec(select(Document).where(Document.reference_number == reference_number, Document.is_deleted == False)).first()

#     # Upload to S3 happens outside this snippet. Assume you got bucket/key.
#     # For now, mock:
#     content = await file.file.read()
#     if not content:
#         raise HTTPException(400, "Empty file")

#     doc_id = uuid.uuid4()
#     # s3_key = f"projects/{project_id}/documents/{doc_id}/{reference_number}"
#     # file_content = await file.read() 

#     safe_filename = reference_number.replace("/", "_").replace("\\", "_")
#     # s3_key = f"projects/{project_id}/documents/{doc_id}/{safe_filename}"


#     doc = doc_crud.get_document_by_id(
#         session=session, document_id=doc_id, project_id=project_id, user=current_user
#     )
    
#     s3_key = f"projects/{project_id}/company/{sender_org.id}/department/{department_id}/documents/{safe_filename}"

#     if not doc:
#         # Create document + FIRST version
#         doc = Document(
#             user_id=current_user.id,
#             project_id=project_id,
#             reference_number=reference_number,
#             document_type=document_type,
#             file_name=file.filename,
#             content_type=file.content_type or "application/octet-stream",
#             file_extension=(file.filename.split(".")[-1] if "." in file.filename else ""),
#             s3_bucket=settings.ASSETS_BUCKET,
#             s3_key=s3_key,
#             status=UploadStatus.COMPLETED,
#             current_document_state=DocumentState.IFR,
#         )
#         session.add(doc)
#         session.flush()

#         v1 = DocumentVersion(
#             document_id=doc.id,
#             version=1,
#             version_code="R01",
#             file_name=file.filename,
#             content_type=file.content_type or "application/octet-stream",
#             s3_bucket=settings.ASSETS_BUCKET,
#             s3_key=s3_key,
#             uploaded_by_user_id=current_user.id,
#             is_current=True,
#             review_code=None,                     
#             document_state=DocumentState.IFR,       # initial state
#         )
#         session.add(v1)
#         doc.current_version_code = v1.version_code
#         doc.current_document_state = v1.document_state

#         session.commit()
#         return {"status": "created", "document_id": str(doc.id), "document_version_id": str(v1.id), "reference_number": doc.reference_number}

#     # Document exists => attempt to create NEXT version
#     current_v = session.exec(
#         select(DocumentVersion).where(
#             DocumentVersion.document_id == doc.id,
#             DocumentVersion.is_current == True,
#             DocumentVersion.is_deleted == False
#         )
#     ).first()
#     if not current_v:
#         raise HTTPException(500, "Document has no current version")

#     # GATE: PM must have set review_code on current version before next upload
#     if current_v.review_code is None:
#         raise HTTPException(409, "Current version is pending PM review. PM must set review code before next version upload.")

#     last_v = session.exec(
#         select(DocumentVersion).where(
#             DocumentVersion.document_id == doc.id,
#             DocumentVersion.is_deleted == False
#         ).order_by(DocumentVersion.version.desc()).limit(1)
#     ).first()

#     next_version_num = (last_v.version + 1) if last_v else 1
#     next_version_code = DocumentEngine.next_revision(last_version=current_v.version_code, last_review_code=current_v.review_code)

#     # flip currents
#     session.exec(
#         update(DocumentVersion)
#         .where(DocumentVersion.document_id == doc.id)
#         .values(is_current=False)
#     )

#     new_v = DocumentVersion(
#         document_id=doc.id,
#         version=next_version_num,
#         version_code=next_version_code,
#         file_name=file.filename,
#         content_type=file.content_type or "application/octet-stream",
#         s3_bucket=settings.ASSETS_BUCKET,
#         s3_key=s3_key,
#         uploaded_by_user_id=current_user.id,
#         is_current=True,
#         review_code=None,                 # awaiting PM review again
#         document_state=DocumentState.IFR, # new upload is IFR by default
#     )
#     session.add(new_v)

#     # update Document pointers
#     doc.s3_bucket = settings.ASSETS_BUCKET
#     doc.s3_key = s3_key
#     doc.file_name = file.filename
#     doc.content_type = file.content_type or doc.content_type
#     doc.status = UploadStatus.COMPLETED
#     doc.current_version_code = new_v.version_code
#     doc.current_document_state = new_v.document_state

#     session.add(doc)
#     session.commit()

#     return {"status": "uploaded_new_version", "document_id": str(doc.id), "document_version_id": str(new_v.id), "version_code": new_v.version_code}


@router.post("/upload")
async def upload_document(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    project_id: uuid.UUID = Form(...),
    document_title: str = Form(...),
    document_type: DocumentType = Form(...),
    discipline: Discipline = Form(...),
    # sender_org,                 # org object with id + name_code + organization_type
    # department_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
):
    
    uploader_org = org_crud.get_organization_id_of_user_in_project(
        session=session, project_id=project_id, 
        user_id=current_user.id
    )

    if not uploader_org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No organization for this user"
        )
    
    # 1) allocate sequence + build reference_number
    sequence = doc_crud.allocate_next_sequence(session, project_id, document_type)  # "000000001"
    reference_number = DocumentEngine.get_doc_reference_number(
        discipline=discipline.value,
        doc_type=document_type.value,
        sender_org_code=uploader_org.name_code,
        sequence=sequence
    )

    # 2) check doc existence by reference_number + project_id (important)
    doc = session.exec(
        select(Document).where(
            Document.project_id == project_id,
            Document.reference_number == reference_number,
            Document.is_deleted == False
        )
    ).first()

    # 3) read the file once (FastAPI UploadFile)
    # content = await file.read()
    # if not content:
    #     raise HTTPException(400, "Empty file")

   

    # 4) persist to temp file (so Celery can pick it up)
    safe_filename = reference_number.replace("/", "_").replace("\\", "_")
    # temp_dir = tempfile.mkdtemp(prefix="lutio_upload_")
    # temp_path = os.path.join(temp_dir, safe_filename)
    # with open(temp_path, "wb") as f:
    #     f.write(content)

    
    # Decide final S3 keys now (so DB records can reference final locations)
    s3_key = f"projects/{project_id}/company/{uploader_org.id}/documents/{safe_filename}"
    stream_to_s3(file=file, s3_key=s3_key)
    
    thumb_s3_key = f"projects/{project_id}/company/{uploader_org.id}/documents/{safe_filename}_thumb.png"

    # 5) If new document: create doc + v1
    doc_uuid_for_path = doc.id if doc else uuid.uuid4()

    if not doc:
        doc = Document(
            id=doc_uuid_for_path,
            user_id=current_user.id,
            project_id=project_id,
            reference_number=reference_number,
            document_type=document_type,
            name = document_title,
            file_name=file.filename,
            content_type=file.content_type or "application/octet-stream",
            file_extension=(file.filename.split(".")[-1] if "." in file.filename else ""),
            s3_bucket=settings.ASSETS_BUCKET,
            s3_key=s3_key,  # final key
            status=UploadStatus.IN_PROGRESS,
            current_document_state=None,
            current_version_code=None,
        )
        session.add(doc)

        state_color = DocumentEngine.get_state_color(state=None, version_code=None)
        progress_percent = DocumentEngine.get_state_progress(state=None)
        history_entry = DocumentVersionStateHistory(
            document_id=doc.id,
            version_id=None,
            state=doc.current_document_state,
            version_code=doc.current_version_code,
            review_code=None,
            reviewer_id=None,
            color_code=state_color,
            progress_percent=progress_percent
        )
        session.add(history_entry)
        session.commit()


        # queue background processing (S3 upload + thumbnail) using IDs
        upload_job = upload_document_task.delay(
            document_id=str(doc.id),
            # document_version_id=str(v.id),
            s3_key=s3_key,
            s3_bucket=settings.ASSETS_BUCKET,
            thumbnail_s3_key=thumb_s3_key,
            # file_extension=doc.file_extension,
            # content_type=doc.content_type,
        )

        # return BackgroundJob(message=f"The document is being transmitted", job_id=transmission_task.id)

        return {
            "status": "created",
            "document_id": str(doc.id),
            # "document_version_id": str(v.id),
            "reference_number": doc.reference_number,
            "job_id": upload_job.id,

        }


@router.get("/me", name="get_my_documents")
async def get_my_documents(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
    project_id: Optional[uuid.UUID] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    """
    Get all documents for the authenticated user with metadata-rich pagination.
    """
    return doc_crud.get_documents_by_user(
        session=session,
        user_id=current_user.id,
        request=request,
        project_id=project_id,
        page=page,
        page_size=page_size
    )

@router.post("/transmit")
async def transmit_document(
    *,
    redis: RedisDep,
    session: SessionDep,
    current_user: CurrentUser,
    # project_id: uuid.UUID = Form(...),
    # name: str = Form(...),
    # document_type: DocumentType = Form(...),
    document_tranmission: DocumentTransmissionCreate
):
    # filename = file.filename or ""
    # ext = filename.split(".")[-1].lower() if "." in filename else ""
    # if ext not in ALLOWED_EXT or (file.content_type not in ALLOWED_MIME):
    #     raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Only PDF/DOC/DOCX files are allowed")
    
    document = doc_crud.get_document_by_doc_id(session=session, document_id=document_tranmission.document_id)

    version_stmt = None
    current_version = None
    if not document:
        version_stmt = select(DocumentVersion).where(
            DocumentVersion.id == document_tranmission.document_id
        )
        current_version = session.exec(version_stmt).first()
        document = doc_crud.get_document_by_doc_id(session=session, document_id=current_version.document_id)


    doc = document or current_version
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    

    project_id = document.project_id
    
    project = project_crud.get_project_by_id(session=session, project_id=project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    receiver = user_crud.get_user_by_id(session=session, id=document_tranmission.receiver_id)

    if not receiver:
        raise HTTPException(status_code=404, detail="Receiver doesn't  exist")
    
    sender_organization = org_crud.get_organization_id_of_user_in_project(
        session=session, user_id=current_user.id, project_id=project_id
    )

    if not sender_organization:
        raise HTTPException(status_code=403, detail="User does not belong to an organization in this project")

    
    try:

        if not current_version:
            # Create Version 1 (R01) automatically from base Document data
            current_version = DocumentVersion(
                document_id=document.id,
                file_name=document.file_name,
                content_type=document.content_type,
                s3_bucket=document.s3_bucket,
                s3_key=document.s3_key,
                uploaded_by_user_id=document.user_id,
                version=1,
                version_code="R01", 
                is_current=True,
                document_state=DocumentState.IFR,
                is_deleted=False
            )
            session.add(current_version)
            session.commit()
        
        transmittal = DocumentTransmittal(
            document_version_id=current_version.id,
            sender_organization_id=sender_organization.id,
            receiver_organization_id=document_tranmission.receiving_org_id,
            receiving_controller_id=document_tranmission.receiver_id,
            transmitted_by_user_id=current_user.id,
            status=UploadStatus.COMPLETED,
            permission=document_tranmission.document_permission,
            visibility_scope=VisibilityScope.INDIVIDUAL if sender_organization.id == document_tranmission.receiving_org_id else VisibilityScope.ORG_ADMIN_ONLY
        )
        session.add(transmittal)

        # 5. Handle Access Grant
        existing_grant = session.exec(
            select(DocumentAccessGrant).where(
                DocumentAccessGrant.document_id == document_tranmission.document_id,
                DocumentAccessGrant.receiver_organization_id == document_tranmission.receiving_org_id,
                DocumentAccessGrant.receiver_id == document_tranmission.receiver_id
            )
        ).first()

        if existing_grant:
            existing_grant.permission = document_tranmission.document_permission
            existing_grant.can_edit = (document_tranmission.document_permission == DocumentPermission.UPDATE)
            existing_grant.is_active = True
            session.add(existing_grant)
        else:
            new_grant = DocumentAccessGrant(
                document_id=document.id,
                receiver_organization_id=document_tranmission.receiving_org_id,
                receiver_id=document_tranmission.receiver_id,
                sender_id=current_user.id,
                sender_organization_id=sender_organization.id,
                permission=document_tranmission.document_permission,
                # resource_type=ResourceType.,
                # resource_id=document.id,
                # subject_type=SubjectType.ORGANIZATION if not receiving_controller_id else SubjectType.USER,
                # subject_id=receiving_org_id if not receiving_controller_id else receiving_controller_id,
                can_view=True,
                can_edit=(document_tranmission.document_permission == DocumentPermission.UPDATE)
            )
            session.add(new_grant)
        
        state_color = DocumentEngine.get_state_color(
            state=current_version.document_state,
            version_code=current_version.version_code
        )
        progress_percent = DocumentEngine.get_state_progress(state=current_version.document_state)
        # 2. Log the change to the Lifecycle History
        history_entry = DocumentVersionStateHistory(
            document_id=current_version.document_id,
            version_id=current_version.id,
            state=current_version.document_state,
            version_code=current_version.version_code,
            review_code=current_version.review_code,
            reviewer_id=current_user.id,
            color_code=state_color,
            progress_percent=progress_percent
            
        )
        session.add(history_entry)
    
        notify_user(
            session, redis, 
            receiver_id=receiver.id, 
            title="Transmittal Received", 
            message=f"You have received a new transmittal",
        )
        
        session.commit()
    except IntegrityError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Access Granted already")

    send_email_task = None
    if current_version:
        send_email_task = send_email_notification_task.delay(
            recipient_email=receiver.email,
            subject=f"New Document Transmittal: {document.file_name}",
            template_name="document_transmittal.html",
            context={
                "receiver_name": receiver.full_name,
                "sender_name": current_user.full_name,
                "sender_org": sender_organization.name,
                "document_name": document.file_name,
                "version_code": current_version.version_code,
                "project_name": project.name,
                "action_url": f"https://lutio.app/projects/{project.id}/documents/{document.id}"
            }
        )
    return {
        "status": "transmitted",
        "version_id": current_version.id,
        "version_code": current_version.version_code,
        "transmittal_id": transmittal.id,
        "task_id": send_email_task.id
    }
   

from fastapi import HTTPException, Query, status, Request
from sqlmodel import func, select
from math import ceil
from app.schema.document import DocumentTransmittalResponse, DocumentTransmittalResponses
from app.models.document import Document, DocumentTransmittal, DocumentVersion
from app.models.user import User
from app.core.constants import PAGE_LIMIT
from app.utils import build_url, get_prev_next_page_num
from app.core.enums.document import DocumentTransmissionRole
from sqlalchemy.orm import aliased
@router.get("/transmitted")
async def get_transmitted_documents(
    *,
    request: Request,
    session: SessionDep,
    who: DocumentTransmissionRole = DocumentTransmissionRole.ALL,
    current_user: CurrentUser,
    project_id: uuid.UUID = None,
    organization_id: uuid.UUID = None,
    page: int = 1,
    page_size: int = 10
):
    """
    Fetch documents transmitted to the user with specific filters.
    - If no filters are provided, all documents are returned.
    - If only project_id is provided, return documents for that project.
    - If only organization_id is provided, return documents for that organization.
    - If both are provided, return documents filtered by both.
    Pagination is supported through `page` and `page_size`.
    """
    

    # filters = []

    # # 1. Apply Role-based filters
    # if who == DocumentTransmissionRole.RECEIVER:
    #     filters.append(DocumentTransmittal.receiving_controller_id == current_user.id)
    #     if organization_id:
    #         filters.append(DocumentTransmittal.receiver_organization_id == organization_id)
    
    # elif who == DocumentTransmissionRole.SENDER:
    #     filters.append(DocumentTransmittal.transmitted_by_user_id == current_user.id)
    #     if organization_id:
    #         filters.append(DocumentTransmittal.sender_organization_id == organization_id)
    # elif who == DocumentTransmissionRole.ALL:
    #     # Use or_ to capture both sent and received documents
    #     role_filter = or_(
    #         DocumentTransmittal.transmitted_by_user_id == current_user.id,
    #         DocumentTransmittal.receiving_controller_id == current_user.id
    #     )
    #     filters.append(role_filter)
        
    #     # If organization_id is provided, show docs where they were 
    #     # the sender at that org OR the receiver at that org
    #     if organization_id:
    #         org_filter = or_(
    #             DocumentTransmittal.sender_organization_id == organization_id,
    #             DocumentTransmittal.receiver_organization_id == organization_id
    #         )
    #         filters.append(org_filter)
    # #     if organization_id:
    # #         filters.append(DocumentTransmittal.sender_organization_id == organization_id)
    # # else
        
    # # 2. Apply Project filter (belongs to the Document table)
    # if project_id:
    #     filters.append(Document.project_id == project_id)

    # # 3. Count total documents matching filters
    # # We must join Transmittal -> Version -> Document to reach the project_id filter
    # count_statement = (
    #     select(func.count())
    #     .select_from(DocumentTransmittal)
    #     .join(DocumentVersion, DocumentTransmittal.document_version_id == DocumentVersion.id)
    #     .join(Document, DocumentVersion.document_id == Document.id)
    #     .where(*filters)
    # )
    # count = session.exec(count_statement).one()

    # # 4. Pagination logic
    # page = max(page or 1, 1)
    # page_size = min(max(page_size or PAGE_LIMIT, 1), PAGE_LIMIT)
    # offset = (page - 1) * page_size
    # total_pages = ceil(count / page_size) if count else 0

    # if count == 0 or page > total_pages:
    #     return {
    #         "data": [],
    #         "count": count,
    #         "page": page,
    #         "page_size": page_size,
    #         "total_pages": total_pages,
    #         "prev_page": None,
    #         "next_page": None,
    #     }

    # # 5. Data Query
    # # We select the fields we need from the joined tables
    # stmt = (
    #     select(
    #         User.full_name.label("username"),
    #         DocumentTransmittal.receiving_controller_id.label("receiver_id"),
    #         DocumentTransmittal.transmitted_by_user_id.label("sender_id"),
    #         Document.id.label("document_id"),
    #         Document.thumbnail_url.label("thumbnail_url"),
    #         Document.name.label("document_name"),
    #         Document.reference_number.label("document_reference_number"),
    #         Document.created_at.label("created_at"),
    #         Document.updated_at.label("updated_at"),
    #     )
    #     .select_from(DocumentTransmittal)
    #     .join(DocumentVersion, DocumentTransmittal.document_version_id == DocumentVersion.id)
    #     .join(Document, DocumentVersion.document_id == Document.id)
    #     # Join User based on the role to show the relevant counterpart name
    #     .join(User, User.id == (
    #         DocumentTransmittal.receiving_controller_id if who == DocumentTransmissionRole.RECEIVER 
    #         else DocumentTransmittal.transmitted_by_user_id
    #     ))
    #     .where(*filters)
    #     .order_by(DocumentTransmittal.created_at.desc())
    #     .offset(offset)
    #     .limit(page_size)
    # )

    # rows = session.exec(stmt).all()
    
    # result = [
    #     {
    #         "username": current_user.full_name,
    #          "user_id": current_user.id, #row.receiver_id if who == DocumentTransmissionRole.RECEIVER  or else row.sender_id,
    #         "document_id": row.document_id,
    #         "document_name": row.document_name,
    #         "thumbnail_url": row.thumbnail_url,
    #         "reference_number": row.document_reference_number,
    #         "created_at": row.created_at,
    #         "updated_at": row.updated_at
    #     } for row in rows
    # ]

    # # 6. Pagination URLs
    # prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)
    
    # query_params = {
    #     "page_size": page_size,
    #     "project_id": project_id,
    #     "organization_id": organization_id,
    #     "who": who.value # Ensure enum is serialized
    # }

    # prev_page = build_url(request, "get_transmitted_documents", {**query_params, "page": prev_page_num}) if prev_page_num else None
    # next_page = build_url(request, "get_transmitted_documents", {**query_params, "page": next_page_num}) if next_page_num else None

    # return {
    #     "data": result,
    #     "count": count,
    #     "page": page,
    #     "page_size": page_size,
    #     "total_pages": total_pages,
    #     "prev_page": prev_page,
    #     "next_page": next_page,
    # }

    # 1. Setup Filters
    filters = []
    if who == DocumentTransmissionRole.RECEIVER:
        filters.append(DocumentTransmittal.receiving_controller_id == current_user.id)
        if organization_id:
            filters.append(DocumentTransmittal.receiver_organization_id == organization_id)
    elif who == DocumentTransmissionRole.SENDER:
        filters.append(DocumentTransmittal.transmitted_by_user_id == current_user.id)
        if organization_id:
            filters.append(DocumentTransmittal.sender_organization_id == organization_id)
    elif who == DocumentTransmissionRole.ALL:
        filters.append(or_(
            DocumentTransmittal.transmitted_by_user_id == current_user.id,
            DocumentTransmittal.receiving_controller_id == current_user.id
        ))
        if organization_id:
            filters.append(or_(
                DocumentTransmittal.sender_organization_id == organization_id,
                DocumentTransmittal.receiver_organization_id == organization_id
            ))

    if project_id:
        filters.append(Document.project_id == project_id)

    # 2. Count Total
    count_statement = (
        select(func.count())
        .select_from(DocumentTransmittal)
        .join(DocumentVersion, DocumentTransmittal.document_version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .where(*filters)
    )
    count = session.exec(count_statement).one()

    # 3. Pagination Setup
    total_pages = ceil(count / page_size) if count > 0 else 0
    offset = (page - 1) * page_size

    # 4. Aliases
    SenderUser = aliased(User, name="sender")
    ReceiverUser = aliased(User, name="receiver")
    SenderOrg = aliased(Organization, name="sender_org")
    ReceiverOrg = aliased(Organization, name="receiver_org")

    # 5. Data Query (Joined with Project table)
    stmt = (
        select(
            DocumentTransmittal.id.label("transmittal_id"),
            DocumentTransmittal.document_version_id.label("version_id"),
            Document.id.label("document_id"),
            Document.project_id.label("actual_project_id"),
            Project.name.label("project_name"), # New field
            Document.name.label("document_name"),
            Document.reference_number.label("reference_number"),
            Document.thumbnail_url.label("thumbnail_url"),
            DocumentTransmittal.created_at.label("transmitted_at"),
            # Sender Details
            SenderUser.id.label("sender_id"),
            SenderUser.full_name.label("sender_name"),
            DocumentTransmittal.sender_organization_id.label("sender_organization_id"),
            SenderOrg.name.label("sender_organization_name"),
            # Receiver Details
            ReceiverUser.id.label("receiver_id"),
            ReceiverUser.full_name.label("receiver_name"),
            DocumentTransmittal.receiver_organization_id.label("receiver_organization_id"),
            ReceiverOrg.name.label("receiver_organization_name"),
        )
        .select_from(DocumentTransmittal)
        .join(DocumentVersion, DocumentTransmittal.document_version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .join(Project, Document.project_id == Project.id) # Added Join
        .join(SenderUser, DocumentTransmittal.transmitted_by_user_id == SenderUser.id)
        .join(ReceiverUser, DocumentTransmittal.receiving_controller_id == ReceiverUser.id)
        .join(SenderOrg, DocumentTransmittal.sender_organization_id == SenderOrg.id)
        .join(ReceiverOrg, DocumentTransmittal.receiver_organization_id == ReceiverOrg.id)
        .where(*filters)
        .order_by(DocumentTransmittal.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )

    rows = session.exec(stmt).all()

    # 6. Format Flat Result
    data = [
        {
            "transmittal_id": row.transmittal_id,
            "project_id": row.actual_project_id,
            "project_name": row.project_name, # Included in payload
            "document_id": row.document_id,
            "version_id": row.version_id,
            "document_name": row.document_name,
            "reference_number": row.reference_number,
            "thumbnail_url": row.thumbnail_url,
            "transmitted_at": row.transmitted_at,
            "user_organization_id": row.sender_organization_id if row.sender_id == current_user.id else row.receiver_organization_id,
            "is_outgoing": row.sender_id == current_user.id,
            "sender_id": row.sender_id,
            "sender_name": row.sender_name,
            "sender_organization_id": row.sender_organization_id,
            "sender_organization_name": row.sender_organization_name,
            "receiver_id": row.receiver_id,
            "receiver_name": row.receiver_name,
            "receiver_organization_id": row.receiver_organization_id,
            "receiver_organization_name": row.receiver_organization_name,
        }
        for row in rows
    ]

    # 7. Pagination Logic
    prev_page_num, next_page_num = get_prev_next_page_num(page=page, total_pages=total_pages)
    query_params = {"page_size": page_size, "project_id": project_id, "organization_id": organization_id, "who": who.value}

    return {
        "data": data,
        "count": count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "prev_page": build_url(request=request, endpoint_func_name="get_transmitted_documents", query_params={**query_params, "page": prev_page_num}) if prev_page_num else None,
        "next_page": build_url(request=request, endpoint_func_name="get_transmitted_documents", query_params={**query_params, "page": next_page_num}) if next_page_num else None,
    }


@router.get("/{document_id}", status_code=status.HTTP_200_OK)
async def get_document(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    document_id: uuid.UUID
):
    """
    Fetch a document for download
    """
    document = doc_crud.get_document_by_doc_id(
        session=session,
        document_id=document_id
    )

    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found"
        )
    
    latest_transmitted_version_stmt = (
        select(DocumentVersion.id)
        .join(DocumentTransmittal, DocumentTransmittal.document_version_id == DocumentVersion.id)
        .where(
            DocumentVersion.document_id == document_id,
            or_(
                DocumentTransmittal.receiving_controller_id == current_user.id,
                DocumentTransmittal.transmitted_by_user_id == current_user.id
            )
        )
        .order_by(desc(DocumentTransmittal.created_at))
        .limit(1)
    )
    
    transmitted_version_id = session.exec(latest_transmitted_version_stmt).first()

    document_url = get_object_from_s3(
        bucket=document.s3_bucket, 
        key=document.s3_key,
        expiration_time=86400
    )

    return {
        "document_id": document.id,
        "document_name": document.name,
        "project_id": document.project_id,
        "document_type": document.document_type,
        "reference_number": document.reference_number,
        "document_url": document_url,
        "version_id": transmitted_version_id
    }


@router.put("/save-edit")
async def save_document_edits(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    version_id: uuid.UUID = Form(...),
    # name: str = Form(...),
    # document_type: DocumentType = Form(...),
    # document_permission: DocumentPermission = Form(...),
    # receiving_org_id: uuid.UUID = Form(...),
    # receiving_controller_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
):
    # filename = file.filename or ""
    # ext = filename.split(".")[-1].lower() if "." in filename else ""
    # if ext not in ALLOWED_EXT or (file.content_type not in ALLOWED_MIME):
    #     raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Only PDF/DOC/DOCX files are allowed")
    
    #Get the document
    document_version = doc_crud.get_document_version_by_id(
        session=session,
        version_id=version_id
    )

    if not document_version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document Version not found"
        )
    
    try:

        stream_to_s3(file=file, s3_key=document_version.s3_key)
    except Exception as e: 
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Streaming upload failed: {str(e)}"
        )
    finally:
        await file.close()
    session.add(document_version)
    session.commit()
    session.refresh(document_version)

    return {
        "message": "Document updated successfully",
        "version_id": document_version.id,
        "updated_at": document_version.updated_at
    }
    
    # project = project_crud.get_project_by_id(session=session, project_id=project_id, user=CurrentUser)
    # if not project:
    #     raise HTTPException(status_code=404, detail="Project not found")
    
    # sender_organization_id = org_crud.get_organization_id_of_user_in_project(
    #     session=session, user_id=current_user.id, project_id=project_id
    # )
    # print("Sender org id", f"{sender_organization_id}")

    # doc_id = uuid.uuid4()
    # s3_key = f"projects/{document.project_id}/documents/{document.id}/{document.file_name}"
    # file_content = await file.read() 

    # safe_filename = filename.replace("/", "_").replace("\\", "_")
    # s3_key = f"projects/{document.project_id}/documents/{document.id}/{document.file_name}"


    # doc = doc_crud.get_document_by_id(
    #     session=session, document_id=doc_id, project_id=project_id, user=current_user
    # )

    # if not doc:
    #     doc = Document(
    #         id=doc_id,
    #         project_id=project_id,
    #         reference_number= generate_document_reference(),
    #         document_type=document_type,
    #         user_id=current_user.id,
    #         name=name,
    #         file_name=safe_filename,
    #         content_type=file.content_type,
    #         file_extension=ext,
    #         s3_bucket=settings.ASSETS_BUCKET,
    #         s3_key=s3_key,
    #         status=UploadStatus.IN_PROGRESS
    #     )
    #     # transmit_documents.delay(file_content, s3_key, settings.ASSETS_BUCKET, doc_id, file.content_type)

    #     session.add(doc)
    #     session.commit()
    #     session.refresh(doc)

    # file_content = await file.read()
    # transmission_task = transmit_documents.delay(
    #     file_content, s3_key, settings.ASSETS_BUCKET, doc_id, file.content_type, 
    #     sender_organization_id ,receiving_org_id, project_id, current_user.id, receiving_controller_id,
    #     document_permission, ext,
    # )

    return BackgroundJob(message=f"The document is being transmitted", job_id=transmission_task.id)


@router.get("/{document_id}/versions", name="get_document_history")
async def get_document_history(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
    document_id: uuid.UUID,
    trasnmission_role: DocumentTransmissionRole,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    """
    View the revision history of a document from newest to oldest.
    Includes version codes (e.g., R01, A01) and review states.
    """
    # Optional: Check if current_user has an AccessGrant for this document_id
    # before showing them the version history.
    
    document = doc_crud.get_document_by_doc_id(session=session, document_id=document_id)

    project_id = document.project_id
    # 1. Identify User's Organization
    user_org = org_crud.get_organization_id_of_user_in_project(
        session=session, user_id=current_user.id, project_id=project_id
    )

    if not user_org:
        raise HTTPException(status_code=403, detail="Not authorized for this project")

    # 2. Delegate to CRUD
    return doc_crud.get_transmitted_document_versions(
        session=session,
        current_user=current_user,
        document_id=document_id,
        user_org_id=user_org.id,
        filter_type=trasnmission_role,
        request=request,
        page=page,
        page_size=page_size
    )

@router.get("/{version_id}/authorized-users", response_model=UsersPublic)
async def get_document_version_users(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    version_id: uuid.UUID
):
    """
    Retrieve a list of all users who have been granted access 
    to the document this version belongs to.
    """
    # 1. Verify the version exists
    version = session.get(DocumentVersion, version_id)
    if not version:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document version not found"
        )
    document = session.get(Document, version.document_id)

    if not document:
        raise HTTPException(status_code=404, detail="Document doesn't exist")

    # 2. Security Check (Optional but recommended)
    # Ensure the 'current_user' actually has access to this doc before 
    # letting them see the list of other authorized users.
    
    user_org = org_crud.get_organization_id_of_user_in_project(session=session,
                                                    user_id=current_user.id,
                                                    project_id=document.project_id)
    if not user_org:
        raise HTTPException(status_code=404, detail="User doesn't belong to an organization")
    # 3. Fetch users via CRUD
    users = doc_crud.get_users_with_document_access(
        session=session, 
        version_id=version_id,
        organization_id=user_org.id,
        current_user=current_user
    )

    if not users:
        raise HTTPException(status_code=404, detail="No user from your organization has access to this version")
    
    return UsersPublic(data=users, count=len(users))
    # return [{"data": user} for user in users]

# @router.post("/{document_id}/upload-version")
# async def upload_document_version(
#     *,
#     session: SessionDep,
#     document_id: uuid.UUID,
#     review_code: ReviewCode = Optional[Form(...)], # User provides the new code like "1, 2,3"
#     document_state: DocumentState = Optional[Form(...)],
#     file: UploadFile = File(...),
#     current_user: CurrentUser
# ):
#     """Upload a new version of an existing document."""
    
#     # 1. Perform S3 Upload (Logic hidden for brevity)
#     # s3_data = await s3_client.upload_file(file) 
#     # s3_key = f"documents/{document_id}/{uuid.uuid4()}_{file.filename}"
#     document = doc_crud.get_document_by_doc_id(session=session, document_id=document_id)

#     if not document:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    
#     project_id = document.project_id
#     user_org = org_crud.get_organization_id_of_user_in_project(
#         session=session, user_id=current_user.id, project_id=project_id
#     )
#     if not user_org:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not part of the prpject")
    
#     s3_key = f"projects/{project_id}/company/{user_org.id}/documents/{document.file_name}"
#     stream_to_s3(file=file, s3_key=s3_key)
    
#     # 2. Save to Database using CRUD
#     new_version = doc_crud.create_new_document_version(
#         session=session,
#         document_id=document_id,
#         file_name=file.filename,
#         s3_bucket=settings.ASSETS_BUCKET,
#         s3_key=s3_key,
#         content_type=file.content_type,
#         uploaded_by=current_user.id,
#         review_code=review_code,
#         document_state=document.current_document_state
#     )

#     return {
#         "message": "New version uploaded successfully",
#         "version_id": new_version.id,
#         "version_number": new_version.version,
#         "version_code": new_version.version_code
#     }

@router.post("/{version_id}/submit")
async def document_version_handover(
    *,
    redis: RedisDep,
    session: SessionDep,
    current_user: CurrentUser,
    version_id: uuid.UUID,
    receiver_id: uuid.UUID,
    review_code: ReviewCode = None,

):
    # 1. Fetch Version and Member details
    version = session.get(DocumentVersion, version_id)
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    document = session.get(Document, version.document_id)

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    project = session.get(Project, document.project_id)
    
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    receiver = session.get(User, receiver_id)
    if not receiver:
        raise HTTPException(status_code=404, detail="User not found")
    
    sender_member = session.exec(
        select(OrganizationMember).where(OrganizationMember.user_id == current_user.id)
    ).first()
    
    receiver_member = session.exec(
        select(OrganizationMember).where(OrganizationMember.user_id == receiver_id)
    ).first()

    if not sender_member or not receiver_member:
        raise HTTPException(status_code=400, detail="Missing organization membership")

    # 3. SPECIAL LOGIC: Director reviewing Admin
    is_special_review = (current_user.role == UserRole.DIRECTOR and receiver.role == UserRole.ADMIN)
    
    new_version_code = version.version_code
    new_state = version.document_state

    # 3. SPECIAL LOGIC: Director reviewing Admin
    is_special_review = (current_user.role == UserRole.DIRECTOR and receiver.role == UserRole.ADMIN)
    
    new_version_code = version.version_code
    new_state = version.document_state

    if is_special_review and review_code:
        # Update Version details based on review
        version.review_code = review_code
        # Logic to move from R01 -> A01 or similar based on your business rules
        new_version_code = DocumentEngine.next_revision(last_version=version.version_code, last_review_code=review_code) 
        new_state = DocumentEngine.map_review_to_state(current_state=version.document_state, review_code=review_code)
        state_color = DocumentEngine.get_state_color(new_state, new_version_code)
        progress_percent = DocumentEngine.get_state_progress(state=new_state)

        version.version_code = new_version_code
        version.document_state = new_state

        document.current_version_code = version.version_code
        document.current_document_state = version.document_state
        session.add(version)
        session.add(document)

        # 2. Log the change to the Lifecycle History
        history_entry = DocumentVersionStateHistory(
            document_id=version.document_id,
            version_id=version.id,
            state=new_state,
            version_code=new_version_code,
            review_code=review_code,
            reviewer_id=current_user.id,
            color_code=state_color,
            progress_percent=progress_percent
        )
        session.add(history_entry)

        if is_special_review and review_code:
            # # Find Admins of both Orgs
            # admin_emails = doc_crud.get_admins_for_handover(
            #     session, 
            #     sender_org_id=sender_member.organization_id, 
            #     receiver_org_id=receiver_member.organization_id
            # )
            
            email_task = send_bulk_admin_review_notification_task.delay(
                sender_org_id = str(sender_member.organization_id),
                receiver_org_id = str(receiver_member.organization_id),
                project_id = str(document.project_id),
                context = {
                    "director_name": current_user.full_name,
                    "review_code": review_code.value,
                    "new_revision": new_version_code,
                    "new_state": new_state,
                    "document_name": version.file_name,
                    "action_url": f"https://lutio.app/documents/{version_id}"
                }
            )

        session.commit()

        return {"status": "completed", "new_revision": new_version_code, "task_id": email_task.id}

    # 2. Execute Handover and Transmittal
    transmittal = doc_crud.handover_with_transmittal(
        session=session,
        version_id=version_id,
        document_id=version.document_id,
        sender_id=current_user.id,
        receiver_id=receiver_id,
        sender_org_id=sender_member.organization_id,
        receiver_org_id=receiver_member.organization_id
    )

    
    notify_user(
        session, redis, 
        receiver_id=receiver_id, 
        title="Document Handover Received", 
        message=f"The document {version.file_name} has been handedover to you",
    )

    session.commit()

    
    email_task = send_handover_email_task.delay(
        receiver_email=receiver.email,
        receiver_name=receiver.full_name,
        sender_name=current_user.full_name,
        document_name=version.file_name,
        project_name= project.name,
        action_url=f"https://lutio.app/documents/{version_id}" 
    )

    # return {"message": "Handover complete and receiver notified."}

    return {
        "message": "Handover completed.",
        "transmittal_id": transmittal.id,
        "version_id": version_id,
        "task_id": email_task.id
    }


# @router.post("/{version_id}/submit")
# async def document_version_handover(
#     *,
#     session: SessionDep,
#     current_user: CurrentUser,
#     version_id: uuid.UUID,
#     receiver_id: uuid.UUID,
#     review_code: Optional[ReviewCode] = None, # Optional Query Param
# ):
#     # 1. Fetch Version, Document, Project, and Users
#     version = session.get(DocumentVersion, version_id)
#     if not version: raise HTTPException(status_code=404, detail="Version not found")
    
#     document = session.get(Document, version.document_id)
#     project = session.get(Project, document.project_id)
#     receiver = session.get(User, receiver_id)

#     # 2. Get Organization Membership & Roles
#     sender_member = session.exec(select(OrganizationMember).where(OrganizationMember.user_id == current_user.id)).first()
#     receiver_member = session.exec(select(OrganizationMember).where(OrganizationMember.user_id == receiver_id)).first()
    
#     if not sender_member or not receiver_member:
#         raise HTTPException(status_code=400, detail="Missing organization membership")

    
#     # 4. Execute Handover
#     transmittal = doc_crud.handover_with_transmittal(
#         session=session,
#         version_id=version_id,
#         document_id=version.document_id,
#         sender_id=current_user.id,
#         receiver_id=receiver_id,
#         sender_org_id=sender_member.organization_id,
#         receiver_org_id=receiver_member.organization_id
#     )

#     # 5. Background Tasks
#     # A. Original Handover Email
#     send_handover_email_task.delay(
#         receiver_email=receiver.email,
#         # ... other params ...
#     )

#     # B. Special Admin Notifications if Reviewed

@router.get("/{document_id}/lifecycle", response_model=list[dict])
async def get_document_version_lifecycle(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    document_id: uuid.UUID
):
    
    # 1. Verification Logic
    # We check if the ID exists in either table
    exists_stmt = select(Document).where(Document.id == document_id)
    if not session.exec(exists_stmt).first():
        version_exists = select(DocumentVersion).where(DocumentVersion.id == document_id)
        if not session.exec(version_exists).first():
            raise HTTPException(status_code=404, detail="Document or Version not found")

    # 2. Build Query
    stmt = (
        select(
            DocumentVersionStateHistory, 
            User.full_name.label("reviewer_name"),
            User.email.label("reviewer_email")
        )
        # Use isouter=True if history can exist without a reviewer (System actions)
        .join(User, DocumentVersionStateHistory.reviewer_id == User.id, isouter=True)
        .where(
            or_(
                DocumentVersionStateHistory.document_id == document_id,
                DocumentVersionStateHistory.version_id == document_id
            )
        )
        .order_by(DocumentVersionStateHistory.created_at.asc())
    )

    results = session.exec(stmt).all()

    # 3. Data Transformation
    return [
        {
            "id": row.DocumentVersionStateHistory.id,
            "document_id": row.DocumentVersionStateHistory.document_id,
            "document_version_id": row.DocumentVersionStateHistory.version_id,
            "state": row.DocumentVersionStateHistory.state.upper() if row.DocumentVersionStateHistory.state else row.DocumentVersionStateHistory.state,
            "color_code": row.DocumentVersionStateHistory.color_code,
            "version_code": f"Code {row.DocumentVersionStateHistory.version_code}" if row.DocumentVersionStateHistory.version_code else row.DocumentVersionStateHistory.version_code,
            "review_code": row.DocumentVersionStateHistory.review_code,
            "progress_percent": row.DocumentVersionStateHistory.progress_percent,
            "reviewer_name": row.reviewer_name,
            "reviewer_email": row.reviewer_email,
            "timestamp": row.DocumentVersionStateHistory.created_at,
        }
        for row in results
    ]

@router.post("/{document_id}/view", status_code=201)
async def log_document_view(
    document_id: uuid.UUID,
    session: SessionDep,
    current_user: CurrentUser
):
    """Call this whenever a user opens a document."""
    view_entry = DocumentViewLog(
        document_id=document_id,
        user_id=current_user.id
    )
    session.add(view_entry)
    session.commit()
    return {"message": "View logged"}