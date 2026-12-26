from datetime import datetime
from pydantic import BaseModel
from app.schemas.common import ORMModel


class NotificationCreate(BaseModel):
    student_id: int
    message_id: int | None = None
    deadline_id: int | None = None
    notification_type: str
    content: str


class NotificationResponse(ORMModel):
    notification_id: int
    student_id: int
    message_id: int | None
    deadline_id: int | None
    notification_type: str
    content: str
    status: str
    sent_at: datetime | None
    created_at: datetime
