from sqlmodel import SQLModel, Field
from pydantic import EmailStr, field_validator
import uuid
from app.core.enums.user import UserRole
from datetime import datetime
from typing import Optional

""" Base Models """
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    # is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)
    # role: UserRole | None = Field(default=None)
    # university_id: uuid.UUID | None = Field(default=None)

    @field_validator("email", mode="before")
    @classmethod
    def email_to_lower(cls, v: str) -> str:
        """Normalizes the email to lowercase before validation."""
        if isinstance(v, str):
            return v.lower().strip()
        return v


"""Properties to receive via API on creation"""
class UserCreate(UserBase):
    role: UserRole = Field(default=UserRole.ENGINEER)
    password: str = Field(min_length=8, max_length=128)
    country_code: str | None = Field(default=None, max_length=4)
    phone_number: str | None = Field(default=None, max_length=15)
    shouldReceiveMarketingEmail: bool | None = Field(default=False)

class VerifiedUserCreate(UserCreate):
   is_verified: bool = True


"""Properties to receive via API on update, all are optional"""
class UserUpdate(UserBase):
    email: EmailStr | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    

class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)
    # role: UserRole | None = Field(default=None)

# class UserRegister(SQLModel):
#     email: EmailStr = Field(max_length=255)
#     password: str = Field(min_length=8, max_length=128)
#     first_name: str | None = Field(default=None, max_length=255)


""""Properties to return via API, id is always required"""
class UserPublic(UserBase):
    id: uuid.UUID
    role: Optional[UserRole] = None 

class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: Optional[int] = None

# This schema defines ONLY what the client sees
class UserResponse(SQLModel):
    id: uuid.UUID
    full_name: str | None = None
    email: EmailStr
    role: str
    country_code: str | None = None
    phone_number: str | None = None
    is_verified: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True # Allows compatibility with ORMs like SQLAlchemy


class UserSchema(SQLModel):
    user_id: uuid.UUID
    user_name: Optional[str] = None
    email: Optional[str] = None
    phone_number: Optional[str] = None
    country_code: Optional[str] = None
    role: UserRole
    is_verified: bool
    org_member_role: UserRole
    specialization: Optional[str]
    organization_id: Optional[uuid.UUID] = None
    organization_name: Optional[str] = None
    joined_at: datetime


class PaginatedUsersOrganizationResponse(SQLModel):
    data: list[UserSchema]
    count: int
    page: int
    total_pages: int
    prev_page: Optional[str] = None  
    next_page: Optional[str] = None 