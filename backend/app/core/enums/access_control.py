from enum import Enum
from typing import Any


class Action(str, Enum):
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    SEND_INVITE = "send_invite"


class Resource(str, Enum):
    PROJECT = "project"
    USER = "user"
    SECTOR = "sector"
    COMPANY = "company"
    PROJECT_ORGANIZATION = "project_organization"


class ResourceType(str, Enum):
    TRANSMITTAL = "transmittal"
    VERSION = "version"

class SubjectType(str, Enum):
    USER = "user"
    DEPARTMENT = "department"

class VisibilityScope(str, Enum):
    ORG_ADMIN_ONLY = "org_admin_only"
    DEPARTMENT = "department"
    INDIVIDUAL = "individual"

    