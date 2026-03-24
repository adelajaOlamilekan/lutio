from sqlmodel import SQLModel, Field
from pydantic import BaseModel, EmailStr, field_validator
import uuid
from app.core.enums.project import ProjectType, CurrencyType
from app.core.enums.user import UserRole

from datetime import date, datetime
from decimal import Decimal
from typing import Optional



""" Base Models """
class ProjectBase(SQLModel):
    name: str = Field(unique=False, index=True, max_length=255)

class ProjectRead(SQLModel):
    id: uuid.UUID
    # user_id: uuid.UUID
    name: str
    project_number: str
    project_type: ProjectType
    address: str
    start_date: date
    end_date: date
    is_deleted: bool
    created_at: datetime
    updated_at: Optional[datetime]

class ProjectCreate(ProjectBase):
    project_type: ProjectType | None
    address: str | None
    start_date: date
    end_date: date
    project_value: Decimal
    currency: CurrencyType

class ProjectCreateResponse(SQLModel):
    message: str
    data: ProjectRead

class ProjectResponseBase(SQLModel):
    name: str
    project_number: str
    project_type: ProjectType
    address: str
    start_date: date
    end_date: date
    is_deleted: bool
    created_at: datetime
    updated_at: Optional[datetime]

class ProjectPublic(ProjectRead):
    id: uuid.UUID
    user_id: uuid.UUID

class ProjectsPublic(SQLModel):
    count: int
    user_id: uuid.UUID
    data: list[ProjectRead]
    page: Optional[int] = None
    total_pages: Optional[int] = None
    prev_page: Optional[str] = None
    next_page: Optional[str] = None


"""" PROJECT INVITE """

class ProjectInviteCreate(SQLModel):
    email: EmailStr
    role: UserRole
    organization_id:  Optional[uuid.UUID] = None
    department_id: Optional[uuid.UUID] = None

    @field_validator("email", mode="before")
    @classmethod
    def email_to_lower(cls, v: str) -> str:
        """Normalizes the email to lowercase before validation."""
        if isinstance(v, str):
            return v.lower().strip()
        return v
    
class ProjectInvitePublic(SQLModel):
    project_id: uuid.UUID
    organization_id: uuid.UUID
    invitee_email: EmailStr
    role: str
    expires_at: str
    valid: bool

class ProjectInviteAcceptRequest(SQLModel):
    password: str = Field(min_length=8, max_length=128)

    # optional: if you want user profile completion
    fullname: str = Field(max_length=255)


""""Attach Organization to Project"""

class ProjectOrgAttachIn(SQLModel):
    organization_id: uuid.UUID

class ProjectOrgRead(SQLModel):
    id: uuid.UUID
    project_id: uuid.UUID
    organization_id: uuid.UUID
    is_active: bool
    # added_by_user_id: uuid.UUID
    is_active: bool
    is_deleted: bool
    created_at: datetime
    updated_at: datetime

class ProjectOrgPublic(ProjectOrgRead):
    added_by_user_id: uuid.UUID

class ProjectOrgAttachResponse(SQLModel):
    message: str
    data: ProjectOrgPublic

class ProjectOrgsPublic(SQLModel):
    count: int
    user_id: uuid.UUID
    data: list[ProjectOrgRead]
    page: Optional[int] = None
    total_pages: Optional[int] = None
    prev_page: Optional[str] = None
    next_page: Optional[str] = None

class ProjectMember(SQLModel):
    user_id: Optional[uuid.UUID] = None 
    name: Optional[str] = None
    email: Optional[str] = None
    organization_name: str
    project_role: UserRole
    joined_at: datetime

class ProjectMembersPublic(SQLModel):
    project_name: str
    members: list[ProjectMember]
    
# class ProjectMembersPublic(SQLModel):
#     data: ProjectMemberReads



# class ProjectOrgResponse(SQLModel):
#     message: str
#     data: 




# --- nested org inside each project ---
class ProjectOrganizationOut(BaseModel):
    organization_id: uuid.UUID
    organization_name: str
    organization_email: Optional[EmailStr] = None
    organization_country: Optional[str] = None
    organization_address: Optional[str] = None

    # fields coming from ProjectOrganization join table
    is_active: bool
    is_deleted: bool
    created_at: datetime
    updated_at: datetime


# --- project item ---
class ProjectWithOrganizationsOut(BaseModel):
    project_id: uuid.UUID
    project_name: str
    project_number: Optional[str] = None

    # if these are enums in your codebase, replace `str` with your Enum types
    project_type: ProjectType

    address: Optional[str] = None
    start_date: date
    end_date: date

    project_value: Decimal
    currency: str  # replace with CurrencyType if you have it as Enum

    created_at: datetime
    updated_at: datetime

    organizations: list[ProjectOrganizationOut] 


# --- paginated wrapper response ---
class PaginatedProjectsWithOrganizationsResponse(BaseModel):
    data: list[ProjectWithOrganizationsOut]
    count: int
    page: Optional[int] = None
    total_pages: Optional[int] = None
    prev_page: Optional[str] = None
    next_page: Optional[str] = None


class ProjectWithOrgCountOut(SQLModel):
    project_id: uuid.UUID
    project_name: str
    project_number: Optional[str] = None

    # Replace with your Enum types if desired
    project_type: ProjectType

    address: Optional[str] = None
    start_date: date
    end_date: date

    project_value: Decimal
    currency: CurrencyType  # replace with CurrencyType if using Enum

    created_at: datetime
    updated_at: datetime

    org_count: int

class PaginatedProjectsWithOrgCountResponse(SQLModel):
    data: list[ProjectWithOrgCountOut]

    count: int

    page: Optional[int] = None
    total_pages: Optional[int] = None

    prev_page: Optional[str] = None
    next_page: Optional[str] = None