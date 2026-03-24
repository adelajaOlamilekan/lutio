import uuid

from sqlmodel import Field, Relationship, String
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Enum, UniqueConstraint, Index
from sqlalchemy.types import LargeBinary


from typing import List, Optional
from app.core.enums.user import UserRole
from app.schema.user import UserBase


class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    country_code: str | None = Field(default=None, max_length=4)
    phone_number: str | None = Field(default=None, max_length=15)
    role: UserRole = Field(
        default=None,
        sa_column=Column(
            String(255),
            nullable=False
        )
        
    )
    # university_id: Optional[uuid.UUID] = Field(
    #     default=None, foreign_key="university.id", nullable=True
    # )
    is_deleted: bool = False
    is_verified: bool = False
    shouldReceiveMarketingEmail: bool = False

    totp_enabled: bool = Field(default=False)
    totp_secret: Optional[bytes] = Field(
        default=None,
        sa_column=Column(LargeBinary, nullable=True),
    )
    totp_temp_secret: Optional[bytes] = Field(
        default=None,
        sa_column=Column(LargeBinary, nullable=True),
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
