from datetime import datetime
from typing import Literal
from pydantic import BaseModel
from app.schemas.common import ORMModel

Urgency = Literal["Urgent", "Normal"]


class MessageCreate(BaseModel):
    student_id: int
    source_id: int
    external_id: str | None = None
    subject: str | None = None
    content: str
    category: str
    urgency: Urgency | None = None
    summary: str | None = None
    detected_language: str | None = None
    received_at: datetime | None = None


class MessageUpdate(BaseModel):
    subject: str | None = None
    content: str | None = None
    category: str | None = None
    urgency: Urgency | None = None
    summary: str | None = None
    detected_language: str | None = None


class MessageResponse(ORMModel):
    message_id: int
    student_id: int
    source_id: int
    external_id: str | None
    subject: str | None
    content: str
    category: str
    urgency: str | None
    summary: str | None
    detected_language: str | None
    received_at: datetime | None
    created_at: datetime
