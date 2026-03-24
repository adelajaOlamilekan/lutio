from sqlmodel import SQLModel, Field, Enum
from typing import Optional
from app.core.enums.document import DocumentPermission, DocumentType
import uuid
from datetime import datetime
from app.core.enums.common import UploadStatus

class DocumentBase(SQLModel):
    name: str = Field(max_length=255, description="The title of the document")
    document_type: DocumentType


class DocumentTransmissionCreate(SQLModel):
    document_permission: DocumentPermission
    receiving_org_id: uuid.UUID
    receiver_id: uuid.UUID
    document_id: uuid.UUID

# class DocumentTransmittalResponse(SQLModel):
#     document_id: uuid.UUID
#     document_name: str
#     reference_number: str
#     document_type: DocumentType
#     content_type: str
#     status: UploadStatus
#     permission: DocumentPermission
#     transmitted_by_user_id: uuid.UUID
#     receiver_organization_id: uuid.UUID
#     receiving_controller_id: uuid.UUID
#     presigned_url: str 
#     created_at: datetime
#     updated_at: datetime

class DocumentTransmittalResponse(SQLModel):
    username: str | None = None
    receiving_controller_id : uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    thumbnail_url : str | None = None 
    reference_number: str| None = None
    created_at : datetime | None = None
    updated_at : datetime | None = None

class DocumentTransmittalResponses(SQLModel):
    data: list[DocumentTransmittalResponse] | None = None
    # "count": count,
    # "page": page,
    # "page_size": page_size,
    # "total_pages": total_pages,
    # "prev_page": prev_page,
    # "next_page": next_page,


from pydantic import BaseModel
from datetime import datetime
import uuid

class DocumentViewLogCreate(SQLModel):
    document_id: uuid.UUID

class DocumentViewResponse(SQLModel):
    id: uuid.UUID
    name: str
    reference_number: str
    progress_count: int
    criticality: str
    active_time: str  # Format HH:MM:SS
    viewed_at: datetime

    class Config:
        from_attributes = True