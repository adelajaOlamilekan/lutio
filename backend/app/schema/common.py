from sqlmodel import SQLModel
import uuid

# Generic message
class BackgroundJob(SQLModel):
    message: str
    job_id: uuid.UUID