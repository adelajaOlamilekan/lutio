import uuid

from pydantic import EmailStr
from sqlmodel import Field, Relationship, SQLModel,  ForeignKey, String
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Enum, UniqueConstraint, Index, Numeric

from typing import List, Optional
from app.core.enums.user import UserRole

from app.schema.project import ProjectBase

from app.core.enums.project import ProjectType, CurrencyType
from datetime import date
from decimal import Decimal
from app.core.enums.user import UserRole

class Project(ProjectBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    
    #This is the superadmin/creator for/of the project
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False) 
   
    project_number: str = Field(default=None)
    project_type: ProjectType = Field(
        sa_column=Column(
            String(255),
            nullable=False
        )
    )
    address: str = Field(default=None, max_length=255)
    start_date: date
    end_date: date
    project_value: Decimal = Field(sa_column=Column(Numeric, nullable=False))
    currency: CurrencyType = Field(
        default=None,
        sa_column=Column(
            String(255),
            nullable=False
        )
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

    __table_args__ = (
        Index("ix_projects_project_number", "project_number"),
        UniqueConstraint("name", "project_number", "user_id", name="uq_project_name__number_owner")
    )


class ProjectInvite(SQLModel, table=True):
    __tablename__ = "project_invite"
    __table_args__ = (
        UniqueConstraint("project_id", "invitee_email", "consumed_at", name="uq_active_invite_project_email"),
        Index("ix_project_invite_token_hash", "token_hash"),
        Index("ix_project_invite_expires_at", "expires_at"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    project_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    organization_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    fullname: str = Field(default=None, max_length=255, nullable=True)
    invitee_email: str = Field(index=True, max_length=255)

    token_hash: str = Field(max_length=128, index=True)

    invited_by_user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
        default=None,
    )

    role: UserRole = Field(
        sa_column=Column(String(255), nullable=False)
    )

    department_id: Optional[uuid.UUID] = Field(
        sa_column=Column(ForeignKey("department.id", ondelete="SET NULL"), nullable=True)
    )

    specialization: str = Field(default=None, max_length=255, nullable=True)  

    invited_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    expires_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )

    consumed_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )

    revoked_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )

class ProjectMember(SQLModel, table=True):
    __tablename__ = "project_member"
    __table_args__ = (
        UniqueConstraint("project_id", "user_id", name="uq_project_member_project_user"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    project_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    organization_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="SET NULL"), nullable=True, index=True)
    )

    role: UserRole = Field(
        sa_column=Column(String(255), nullable=False)
    )

    department_id: Optional[uuid.UUID] = Field(
        sa_column=Column(ForeignKey("department.id", ondelete="SET NULL"), nullable=True)
    )
    #Defines the work of the user like plumbing, electrician etc
    specialization: str | None = Field(default=None, max_length=255)

    invited_by_user_id: uuid.UUID | None = Field(
        default=None,
        sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
    )

    invited_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    accepted_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )

    # optional: implement invited/pending" state:
    is_active: bool = Field(default=True) 

class ProjectOrganization(SQLModel, table=True):
    __tablename__ = "project_organization"
    __table_args__ = (
        UniqueConstraint("project_id", "organization_id", name="uq_project_org"),
        Index("ix_project_org_project", "project_id"),
        Index("ix_project_org_org", "organization_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    project_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("project.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    organization_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    added_by_user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    is_active: bool = Field(default=True)
    is_deleted: bool = Field(default=False)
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