from pydantic import BaseModel, ConfigDict, Field, computed_field
from typing import Optional, Dict, Any, List
import uuid
from datetime import datetime

class CommentLocation(BaseModel):
    x: float
    y: float
    w: float 
    h: float
    page: int

class CommentCreate(BaseModel):
    comment: str
    geometry: Optional[CommentLocation] = None
    comment_id: Optional[uuid.UUID] = None

class CommentRead(BaseModel):
    # Use ConfigDict for Pydantic v2 compatibility with SQLModel
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    revision_id: uuid.UUID
    user_id: Optional[uuid.UUID]
    parent_id: Optional[uuid.UUID]
    comment: str
    geometry: Optional[Dict[str, Any]]
    is_resolved: bool
    created_at: datetime
    updated_at: datetime
    
    author: Optional[str] = None
    author_role: Optional[str] = None
    is_target: Optional[bool] = False 
    child_replies: List["CommentRead"] = Field(default_factory=list, exclude=True)

    # 2. This makes it show up as "replies" in your final JSON output
    @computed_field
    def replies(self) -> List["CommentRead"]:
        return self.child_replies
    
CommentRead.model_rebuild()