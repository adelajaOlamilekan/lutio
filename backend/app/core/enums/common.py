from enum import Enum

class Case(str, Enum):
    TITLE = "title"
    LOWER = "lower"
    UPPER = "upper"

class UploadStatus(str, Enum):
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"