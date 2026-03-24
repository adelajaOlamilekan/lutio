from pydantic import BaseModel, ConfigDict, Field, computed_field
from typing import Optional, Dict, Any, List
import uuid
from datetime import datetime

class AnalyticsTaskedToMe(BaseModel):
    assigned_to_me: int
    pending: int
    completed: int
    overdue: int