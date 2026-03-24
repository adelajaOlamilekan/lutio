import uuid

from pydantic import EmailStr
from sqlmodel import Field, Relationship, SQLModel, Text, String
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Enum, UniqueConstraint, Index, ForeignKey


from typing import List, Optional

from app.schema.organization import OrganizationBase, SectorBase
from app.core.enums.user import UserRole
from app.core.enums.organization import OrgType

class Organization(OrganizationBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    # the creator of the organization
    user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False),
    )
    sector_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("sector.id", ondelete="CASCADE"), nullable=False),
    )
    organization_type : OrgType = Field(
        sa_column=Column(String(255), nullable=True)
    )
    organization_email: EmailStr = Field(unique=True, index=True, max_length=255, nullable=True)
    country: str | None = Field(default=None, max_length=255)
    description: str | None = Field(
        default=None, 
        sa_column=Column(Text),
        description="A detailed explanation of the company"
    )
    address: str | None = Field(default=None, max_length=255)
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


class Sector(SectorBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    #the creator of the sector
    user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False),
    )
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

class OrganizationMember(SQLModel, table=True):
    __tablename__ = "organization_member"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_org_member_org_user"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    organization_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    department_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("department.id", ondelete="SET NULL"), nullable=True, index=True)
    )
    #The user who is part of this organization
    user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    )

    invited_by_user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"), nullable=False, index=True)
    )

    #Defines access level
    role: UserRole = Field(
        sa_column=Column(String(255), nullable=False)
    )

    #Defines the work of the user like plumbing, electrician etc
    specialization: str | None = Field(default=None, max_length=255)

    joined_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )

class Department(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    __table_args__ = (
        UniqueConstraint("name", "organization_id", name="uq_dept_name_org"),
    )
    name: str = Field(index=True, max_length=255)
    organization_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("organization.id", ondelete="CASCADE"), nullable=False)
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(timezone.utc)
        )
    )

    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(
            DateTime(timezone=True),
            default=lambda: datetime.now(timezone.utc),
            onupdate=lambda: datetime.now(timezone.utc)
        )
    )

    __table_args__ = (
        UniqueConstraint("name", "organization_id", name="uq_dept_name_org"),
    )
