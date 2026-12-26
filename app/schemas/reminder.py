from datetime import datetime
from pydantic import BaseModel
from app.schemas.common import ORMModel


class ReminderCreate(BaseModel):
    deadline_id: int
    scheduled_at: datetime
    channel: str = "Telegram"


class ReminderStatusUpdate(BaseModel):
    status: str


class ReminderResponse(ORMModel):
    reminder_id: int
    deadline_id: int
    scheduled_at: datetime
    channel: str
    status: str
    sent_at: datetime | None
