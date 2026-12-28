from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.entities import AcademicSource, StudentSource, Message
from app.services.processing_service import process_message


@dataclass(frozen=True)
class CollectedMessage:
    external_id: str | None
    sender: str | None
    subject: str | None
    content: str
    received_at: datetime | None


def send_to_processing(
    db: Session,
    subscription: StudentSource,
    source: AcademicSource,
    message: CollectedMessage,
) -> Message | None:
    return process_message(
        db=db,
        student_id=subscription.student_id,
        source_id=source.source_id,
        external_id=message.external_id,
        sender=message.sender,
        subject=message.subject,
        content=message.content,
        received_at=message.received_at,
    )
