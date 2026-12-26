from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field
from app.schemas.common import ORMModel


class DeadlineCreate(BaseModel):
    message_id: int
    title: str
    due_at: datetime
    extraction_confidence: float | None = Field(default=None, ge=0, le=1)


class DeadlineDecision(BaseModel):
    status: Literal["Confirmed", "Rejected"]


class DeadlineResponse(ORMModel):
    deadline_id: int
    message_id: int
    title: str
    due_at: datetime
    status: str
    extraction_confidence: float | None
    confirmed_at: datetime | None
    created_at: datetime
