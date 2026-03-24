from enum import Enum

class UserRole(str, Enum):
    APPADMIN = "appadmin"
    SUPERADMIN = "superadmin"
    ADMIN = "admin"
    MANAGER = "manager"
    ENGINEER = "engineer"
    DIRECTOR = "director"

class Discipline(Enum):
    PROJECT_MANAGEMENT = "pmc"
    HSE = "hse"
    QA_QC_CERTIFICATION = "qac"
    PROCESS = "pro"
    PIPING = "pip"
    INSTRUMENTATION_CONTROL = "ics"
    ELECTRICAL = "ele"
    CIVIL_STRUCTURAL = "str"
    MECHANICAL = "mec"
    TECHNICAL_SAFETY = "saf"
    PIPELINE = "ppl"
    CORROSION = "cor"