from datetime import datetime
from pydantic import BaseModel
from app.schemas.common import ORMModel


class SourceCreate(BaseModel):
    name: str
    source_type: str
    source_url: str | None = None


class SourceResponse(ORMModel):
    source_id: int
    name: str
    source_type: str
    source_url: str | None
    is_active: bool
    created_at: datetime


class SubscriptionCreate(BaseModel):
    student_id: int
    source_id: int
    is_enabled: bool = True
