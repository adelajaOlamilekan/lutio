import uuid

from pydantic import EmailStr
from sqlmodel import (
    Field, Relationship, SQLModel,  ForeignKey, 
    String, Integer, JSON, Text, Boolean
)
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Enum, UniqueConstraint, Index

from typing import List, Optional, Dict, Any
from app.core.enums.user import UserRole
from app.core.enums.document import DocumentType, DocumentPermission, ReviewCode, DocumentState
from app.core.enums.common import UploadStatus
from app.core.enums.access_control import VisibilityScope, ResourceType, SubjectType

from app.schema.project import ProjectBase
from app.schema.document import DocumentBase

# from app.core.enums.project import ProjectType, CurrencyType
# from datetime import date
# from decimal import Decimal
from app.core.enums.user import UserRole

class Document(DocumentBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    
    #This is the admin of the originating organization / uploader
    user_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True))

    project_id: uuid.UUID = Field(sa_column=Column(ForeignKey("project.id", ondelete="CASCADE"), nullable=True, index=True))

    #This is the document taxonomy
    reference_number: str = Field(default=None, unique=True)

    document_type: DocumentType = Field(
        sa_column=Column(
            String(255),
            nullable=False
        )
    )

    file_name: str = Field(max_length=255)
    content_type: str = Field(max_length=255)
    file_extension: str = Field(max_length=20)
    s3_bucket: str = Field(max_length=255)
    s3_key: str = Field(max_length=1024, index=True, nullable=True)
    thumbnail_s3_key : str = Field(max_length=1024, nullable=True)
    thumbnail_url: str | None = Field(default=None, max_length=1024)
    status: UploadStatus = Field(
        sa_column=Column(String(255), nullable=False),
        default=UploadStatus.IN_PROGRESS
    )
    current_version_code: str = Field(max_length=255, nullable=True)
    current_document_state: DocumentState = Field(
        sa_column=Column(String(255), nullable=True)
    )
    is_deleted: bool = False
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(timezone.utc)
        )
    )

    updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=lambda: datetime.now(timezone.utc),
            onupdate=lambda: datetime.now(timezone.utc)
        )
    )

    # __table_args__ = (
    #     Index("ix_projects_project_number", "project_number"),
    # )

class DocumentVersion(SQLModel, table=True):
    __tablename__ = "document_version"
    __table_args__ = (
        # One version number per document (v1, v2, v3...)
        UniqueConstraint("document_id", "version", name="uq_document_version_doc_version"),
        Index("ix_document_version_doc_created", "document_id", "created_at"),
        Index("ix_document_version_doc_version", "document_id", "version"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


    document_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("document.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    # --- File metadata (highly recommended) ---
    file_name: str = Field(max_length=255, nullable=False)
    # content_type: str = Field(
    #     default="application/octet-stream",
    #     sa_column=Column(max_length=255, nullable=False),
    # )
    content_type: str = Field(max_length=255)
    # file_size: int = Field(
    #     sa_column=Column(BigInteger, nullable=False)
    # )

    s3_bucket: str = Field(max_length=255)
    s3_key: str = Field(max_length=1024, index=True)

    # Optional: integrity / dedupe
    # checksum_sha256: Optional[str] = Field(
    #     default=None,
    #     sa_column=Column(String(64), nullable=True, index=True),
    # )

    # # Where the file lives (S3 URL, local path, CDN URL, etc.)
    # storage_url: str = Field(
    #     sa_column=Column(Text, nullable=False)
    # )

    # Optional: version note (e.g. "Fixed title block", "Updated spec")
    # change_note: Optional[str] = Field(
    #     default=None,
    #     sa_column=Column(Text, nullable=True),
    # )

    # who uploaded this version
    uploaded_by_user_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True),
    )

    is_deleted: bool = Field(default=False)
    is_current: bool = Field(default=False)
    version: int = Field(nullable=False) # 1, 2, 3
    version_code: str = Field(max_length=255, nullable=False) # R01, R02, A01
    review_code: Optional[ReviewCode] = Field(default=None, sa_column=Column(Integer, nullable=True))
    document_state : DocumentState = Field(sa_column=Column(String(255), nullable=False), default=DocumentState.IFR)

    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    )

    updated_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    )

class DocumentTransmittal(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    document_version_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("document_version.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    sender_organization_id : uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    receiver_organization_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    receiving_controller_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        default=None,
    )
    transmitted_by_user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        default=None,
    )

    status: UploadStatus = Field(
        sa_column=Column(String(255), nullable=False),
        default=UploadStatus.IN_PROGRESS
    )
    permission: DocumentPermission = Field(
        sa_column=Column(String(255), nullable=False)
    )

    visibility_scope: VisibilityScope = Field(sa_column=Column(String(255), nullable=False), default=VisibilityScope.ORG_ADMIN_ONLY)
    edit_locked : bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))

    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(timezone.utc)
        )
    )

    updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=lambda: datetime.now(timezone.utc),
            onupdate=lambda: datetime.now(timezone.utc)
        )
    )
    revoked_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime(timezone=True), nullable=True))



class DocumentAccessGrant(SQLModel, table=True):
    __tablename__ = "documents_access_grant"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "receiver_organization_id",
            "receiver_id",
            name="uq_doc_access_grant_unique"
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    document_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("document.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    # Organization that has access
    receiver_organization_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    # Optional: specific user inside org
    receiver_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=True, index=True)
    )

    # receiver_organization_id: uuid.UUID = Field(
    #     sa_column=Column(ForeignKey("organization.id", ondelete="SET NULL"), nullable=True)
    # )

    sender_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=True, index=True)
    )

    sender_organization_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="SET NULL"), nullable=True)
    )

    permission: DocumentPermission = Field(
        sa_column=Column(String(255), nullable=False)
    )

    # resource_type: ResourceType = Field(sa_column=Column(String(255), nullable=False))
    # resource_id: uuid.UUID = Field(index=True)

    # subject_type: SubjectType = Field(sa_column=Column(String(255), nullable=False))
    # subject_id: uuid.UUID = Field(index=True)

    can_view: bool = Field(default=True, sa_column=Column(Boolean, nullable=False, default=True))
    can_edit: bool = Field(default=False, sa_column=Column(Boolean, nullable=False, default=False))


    is_active: bool = Field(default=True)

    granted_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False,
                         default=lambda: datetime.now(timezone.utc))
    )

    revoked_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True)
    )

class Comment(SQLModel, table=True):
    # __table_args__ = (
    #     Index("ix_annotations_revision_updated", "revision_id", "updated_at"),
    #     Index("ix_annotations_revision_dept", "revision_id", "dept"),
    # )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    revision_id : uuid.UUID = Field(sa_column=Column(ForeignKey("document_version.id", ondelete="RESTRICT"), nullable=False))

    user_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True, index=True)
    )
    # dept = Column(String, nullable=False)

    # example: {"x":0.5,"y":0.2,"w":0.1,"h":0.05,"page":1}

    # 2. Threading Logic (Self-Reference)
    # If parent_id is NULL, it's a top-level markup.
    # If parent_id has a value, it's a reply to that specific comment ID.
    parent_id: Optional[uuid.UUID] = Field(
        default=None,
        sa_column=Column(
            ForeignKey("comment.id", ondelete="CASCADE"), 
            nullable=True, 
            index=True
        )
    )

    # 3. Content & Metadata
    # Geometry is usually required for the first comment (markup) 
    # but optional for replies in the thread.
    geometry: Optional[Dict[str, Any]] = Field(
        default=None, 
        sa_column=Column(JSON, nullable=True)
    )
    # geometry:dict = Field(sa_column=(Column(JSON, nullable=False)))

    comment: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    is_resolved: bool = Field(default=False)

    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(timezone.utc)
        )
    )

    updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=lambda: datetime.now(timezone.utc),
            onupdate=lambda: datetime.now(timezone.utc)
        )
    )

    # 5. SQLModel Relationships
    # Allows you to access 'comment.replies' to see the conversation tree
    replies: List["Comment"] = Relationship(
        back_populates="parent",
        sa_relationship_kwargs={
            "remote_side": "Comment.id", 
            "cascade": "all, delete-orphan",
            "order_by": "Comment.created_at",
            "single_parent": True,
            "lazy": "selectin"
        }
    )
    
    # Allows you to access 'comment.parent' to see what it's replying to
    parent: Optional["Comment"] = Relationship(
        back_populates="replies"
    )
    
    # 6. Database Optimization
    __table_args__ = (
        Index("ix_comment_revision_created", "revision_id", "created_at"),
    )

class DocSequenceCounter(SQLModel, table=True):
    """
    Atomic counter per (project, doc_type)
    """
    __tablename__ = "doc_sequence_counters"
    __table_args__ = (
        UniqueConstraint("project_id", "doc_type", name="uq_project_doctype_counter"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    # id: int  = Field(default=None, primary_key=True)
    project_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("project.id", ondelete="RESTRICT"), nullable=False)
    )
    # project_id: uuid.UUID = Field(sa_column=Column(ForeignKey("project.id", ondelete="RESTRICT")), nullable=False)
    doc_type: DocumentType = Field(sa_column=Column(String, nullable=False))
    last_value: int = Field(default=0)


    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(timezone.utc)
        )
    )
    
    updated_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            default=lambda: datetime.now(timezone.utc),
            onupdate=lambda: datetime.now(timezone.utc)
        )
    )

class DocumentVersionStateHistory(SQLModel, table=True):
    __tablename__ = "document_version_state_history"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    
    # Link to the main Document instead of the specific Version
    document_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("document.id", ondelete="CASCADE", name="fk_doc_history_document_id"), 
            nullable=False, 
            index=True
        )
    )

    version_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("document_version.id", ondelete="SET NULL", name="state_history_version_id_fkeys"), 
            nullable=True, 
            index=True
        )
    )
    
    state: DocumentState = Field(sa_column=Column(String(255), nullable=True))
    
    color_code: str = Field(default="#9CA3AF", sa_column=Column(String(255), nullable=False))

    version_code: str = Field(max_length=255, nullable=True) # R01, R02, A01

    review_code: Optional[ReviewCode] = Field(
        default=None, 
        sa_column=Column(Integer, nullable=True)
    )
    
    reviewer_id: uuid.UUID = Field(
        sa_column=Column(
            ForeignKey("user.id", ondelete="SET NULL", name="fk_state_history_actor_id"), 
            nullable=True
        )
    )

    progress_percent: int = Field(default=30, sa_column=Column(Integer, nullable=False))


    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True), 
            nullable=False, 
            default=lambda: datetime.now(timezone.utc)
        )
    )

    # Adding an explicit index name for performance tracking
    __table_args__ = (
        Index("ix_state_history_version_created", "version_id", "created_at"),
    )


class DocumentViewLog(SQLModel, table=True):
    __tablename__ = "document_view_log"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    
    document_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("document.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    
    user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    viewed_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True), 
            nullable=False, 
            default=lambda: datetime.now(timezone.utc),
            index=True
        )
    )

    # Metadata (Optional but helpful for analytics)
    # ip_address: Optional[str] = Field(default=None, max_length=45)
    # user_agent: Optional[str] = Field(default=None, max_length=255)