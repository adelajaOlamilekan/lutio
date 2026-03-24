from sqlmodel import SQLModel, Field
from pydantic import EmailStr, field_validator
import uuid
from typing import Optional
from datetime import date, datetime
from app.core.enums.organization import OrgType

""" Base Models """
class OrganizationBase(SQLModel):
    name: str = Field(index=True, max_length=255)
    name_code: str = Field(max_length=10, nullable=True)

class SectorBase(SQLModel):
    name: str = Field(index=True, max_length=255)
    
"""Properties to receive via API on creation"""
class OrganizationCreate(OrganizationBase):
    sector_id: uuid.UUID

    @field_validator("name", mode="before")
    def name_to_title_case(cls, v):
        if isinstance(v, str):
            return v.title()
        return v
    
    @field_validator("country", mode="before")
    def country_to_title_case(cls, c):
        if isinstance(c, str):
            return c.title()
        return c

   # Extra fields neeeded 
    organization_email: Optional[EmailStr] = None
    country: Optional[str] = None
    description: Optional[str] = None
    address: Optional[str] = None
    organization_type: OrgType

class OrganizationUpdate(SQLModel):
    """Properties to receive via API on update (all optional)"""
    name: Optional[str] = Field(default=None, max_length=255)
    name_code: Optional[str] = Field(default=None, max_length=10)
    sector_id: Optional[uuid.UUID] = None
    organization_email: Optional[EmailStr] = None
    country: Optional[str] = None
    description: Optional[str] = None
    address: Optional[str] = None
    organization_type: Optional[OrgType] = None

class SectorCreate(SectorBase):
    @field_validator("name", mode="before")
    def name_to_title_case(cls, v):
        if isinstance(v, str):
            return v.title()
        return v


"""Properties to receive via API on update, all are optional"""
# class OrganizationUpdate(OrganizationBase):
#     pass
#     # email: EmailStr | None = Field(default=None, max_length=255)
#     # password: str | None = Field(default=None, min_length=8, max_length=128)
    

class OrganizationUpdateMe(SQLModel):
    pass
    # full_name: str | None = Field(default=None, max_length=255)
    # email: EmailStr | None = Field(default=None, max_length=255)
    # role: UserRole | None = Field(default=None)


""""Properties to return via API, id is always required"""

class OrganizationRead(SQLModel):
    id: uuid.UUID
    name: str
    name_code: str
    # user_id: uuid.UUID  # The creator/admin of the organization
    sector_id: uuid.UUID # The sector this organization belongs to
    organization_email: Optional[EmailStr] = None
    country: Optional[str] = None
    description: Optional[str] = None
    address: Optional[str] = None
    organization_type: OrgType
    is_deleted: bool
    created_at: datetime
    updated_at: Optional[datetime]

class OrganizationPublic(OrganizationRead):
    # id: uuid.UUID
    user_id: uuid.UUID
    # sector_id: uuid.UUID
    # created_at: datetime
    # updated_at: Optional[datetime]

class OrganizationsPublic(SQLModel):
    user_id: uuid.UUID 
    count: int
    data: list[OrganizationRead]


class SectorRead(SQLModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: Optional[datetime]

class SectorPublic(SectorRead):
    # id: uuid.UUID
    user_id: Optional[uuid.UUID] 
    # name: str

class SectorsPublic(SQLModel):
    count: int
    user_id: uuid.UUID
    data: list[SectorRead]

"""
CREATE RESPONSE
"""
class OrganizationCreateResponse(SQLModel):
    message: str
    data: OrganizationPublic

class SectorCreateResponse(SQLModel):
    message: str
    data: SectorPublic


class OrganizationSchema(SQLModel):
    organization_id: uuid.UUID
    organization_name: str
    organization_email: EmailStr
    organization_country: str
    organization_address: str
    is_active: bool
    is_deleted: bool
    created_at: datetime
    updated_at: datetime


class PaginatedOrganizationsResponse(SQLModel):
    data: list[OrganizationSchema]
    count: int
    page: Optional[int] = None
    total_pages: Optional[int] = None
    prev_page: Optional[str] = None
    next_page: Optional[str] = None 
    user_id: uuid.UUID



# Base properties shared across all schemas
class DepartmentBase(SQLModel):
    name: str = Field(index=True, max_length=255)
    description: Optional[str] = Field(default=None, max_length=500)

# Properties to receive on Department creation
class DepartmentCreate(DepartmentBase):
    organization_id: uuid.UUID

    @field_validator("name", mode="before")
    def name_to_title_case(cls, v):
        if isinstance(v, str):
            return v.title()
        return v
    
# Properties to return via API
class DepartmentRead(DepartmentBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    created_at: datetime
    updated_at: Optional[datetime]

class DepartmentsPublic(SQLModel):
    count: int
    data: list[DepartmentRead]

class DepartmentCreateResponse(SQLModel):
    message: str
    data: DepartmentRead