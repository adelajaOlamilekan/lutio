import uuid
from sqlmodel import SQLModel, Field, Column, DateTime, Index
from datetime import datetime, timezone
from sqlalchemy import Column, ForeignKey, DateTime, String
from typing import Optional

def utcnow():
    return datetime.now(timezone.utc)

class SignupOtp(SQLModel, table=True):
    __tablename__ = "signup_otps"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    user_id: uuid.UUID = Field(foreign_key="user.id", index=True, nullable=False)

    email: str = Field(index=True, max_length=255, nullable=False)

    otp_hash: str = Field(max_length=128, nullable=False)

    expires_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )

    attempts_left: int = Field(default=5, nullable=False)

    verified: bool = Field(default=False, nullable=False)

    used_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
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
    
    # - "latest active OTP for email/user"
    # - filter by active/unexpired quickly
    __table_args__ = (
        Index("ix_signup_otps_user_active", "user_id", "verified", "expires_at"),
        Index("ix_signup_otps_email_active", "email", "verified", "expires_at"),
    )


class BackupCode(SQLModel, table=True):
    __tablename__ = "backup_codes"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), index=True, nullable=False)
    )

    code_hash: str = Field(sa_column=Column(String(255), nullable=False))

    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True), 
            nullable=False, 
            default=lambda: datetime.now(timezone.utc)
        )
    )

    used_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
