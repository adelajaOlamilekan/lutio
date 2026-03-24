import uuid
from sqlmodel import (
    Field, Relationship, SQLModel,  ForeignKey, 
    String, Integer, JSON, Text, Boolean
)
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Enum, UniqueConstraint, Index

from typing import List, Optional, Dict, Any


class Notification(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    # sender_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    receiver_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    title: str
    message: str
    is_read: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)

    # Relationship to your User model
    # user: "User" = Relationship(back_populates="notifications")