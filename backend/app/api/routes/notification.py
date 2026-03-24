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
    stream_to_s3
)
from app.core.config import settings
from app.models.document import Document, DocumentAccessGrant, DocumentVersionStateHistory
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
from app.schema.document import DocumentTransmittalResponse, DocumentTransmissionCreate
from app.core.enums.user import Discipline, UserRole
from app.schema.user import UserPublic, UsersPublic
from typing import Optional
from sqlmodel import update, func
import os
import tempfile
from app.core.enums.access_control import VisibilityScope, ResourceType
from sqlalchemy.exc import IntegrityError
from sqlmodel import or_, desc, select
from app.models.notification import Notification
from app.core.constants import NOTIFICATION_REDIS_KEY
from app.utils import paginate

router = APIRouter(prefix="/notification", tags=["Notification"])

@router.get("/me", response_model=dict)
async def get_my_notifications(
    *,
    request: Request,
    session: SessionDep,
    redis: RedisDep,
    current_user: CurrentUser,
    page: int = 1,
    page_size: int = 10
):
    redis_key = f"{NOTIFICATION_REDIS_KEY}:{current_user.id}"
    
    # 1. Handle Unread Count (Cache-Aside Pattern)
    unread_count = redis.hget(redis_key, "unread_count")
    if unread_count is None:
        count_stmt = select(func.count()).where(
            Notification.receiver_id == current_user.id,
            Notification.is_read == False
        )
        unread_count = session.exec(count_stmt).one()
        redis.hset(redis_key, "unread_count", unread_count)
        redis.expire(redis_key, 86400)
    else:
        unread_count = int(unread_count)

    # 2. Prepare the Notification Statement
    stmt = (
        select(Notification)
        .where(Notification.receiver_id == current_user.id)
        .order_by(Notification.created_at.desc())
    )

    # 3. Use the Helper
    paginated_data = paginate(
        request=request,
        session=session,
        stmt=stmt,
        page=page,
        page_size=page_size,
        endpoint_name="get_my_notifications"
    )

    # 4. Inject the unread_count into the response
    paginated_data["unread_count"] = unread_count
    return paginated_data

@router.patch("/{notification_id}/read")
async def mark_notification_as_read(
    *,
    session: SessionDep,
    redis: RedisDep,
    current_user: CurrentUser,
    notification_id: uuid.UUID
):
    # 1. Find the notification
    notification = session.get(Notification, notification_id)
    if not notification or notification.receiver_id != current_user.id:
        raise HTTPException(status_code=404, detail="Notification not found")

    # 2. Only update if it's currently unread
    if not notification.is_read:
        notification.is_read = True
        session.add(notification)
        session.commit()

        # 3. Decrement Redis unread_count
        redis_key = f"{NOTIFICATION_REDIS_KEY}:{current_user.id}"
        # hincrby with -1 decrements the value
        # we use max(0, result) logic or simple decrement
        new_count = redis.hincrby(redis_key, "unread_count", -1)
        
        # Safety check: ensure count never goes below 0
        if new_count < 0:
            redis.hset(redis_key, "unread_count", 0)

    return {"message": "Notification read successfully", "is_read": True}


@router.post("/mark-all-read")
async def mark_all_notifications_as_read(
    *,
    session: SessionDep,
    redis: RedisDep,
    current_user: CurrentUser
):
    
    stmt = (
        update(Notification)
        .where(Notification.receiver_id == current_user.id)
        .where(Notification.is_read == False)
        .values(is_read=True)
    )
    session.exec(stmt)
    session.commit()

    # 2. Update Redis (The Fast Cache)
    # We reset the hash key to 0
    redis_key = f"{NOTIFICATION_REDIS_KEY}:{current_user.id}"
    redis.hset(redis_key, "unread_count", 0)

    return {"message": "All notifications marked as read"}

@router.patch("/{notification_id}/unread")
async def mark_notification_as_unread(
    *,
    notification_id: uuid.UUID,
    session: SessionDep,
    redis: RedisDep,
    current_user: CurrentUser
):
    # 1. Fetch the specific notification
    notification = session.get(Notification, notification_id)
    
    # 2. Security Check: Does it exist and belong to this user?
    if not notification or notification.receiver_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Notification not found"
        )

    # 3. Only update if it's currently marked as 'read'
    # This prevents double-incrementing the Redis counter
    if notification.is_read:
        notification.is_read = False
        session.add(notification)
        session.commit()

        # 4. Increment the Redis counter
        redis_key = f"{NOTIFICATION_REDIS_KEY}:{current_user.id}"
        redis.hincrby(redis_key, "unread_count", 1)

    return {"message": "Notification marked as unread", "is_read": False}