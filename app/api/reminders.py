from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.entities import Deadline, Reminder
from app.schemas.reminder import ReminderCreate, ReminderResponse, ReminderStatusUpdate
from app.services.reminder_service import create_reminder

router = APIRouter(prefix="/reminders", tags=["Reminders"])


@router.post("/", response_model=ReminderResponse, status_code=status.HTTP_201_CREATED)
def add_reminder(payload: ReminderCreate, db: Session = Depends(get_db)):
    deadline = db.get(Deadline, payload.deadline_id)
    if deadline is None:
        raise HTTPException(status_code=404, detail="Deadline not found.")
    return create_reminder(db, deadline, payload)


@router.get("/", response_model=list[ReminderResponse])
def list_reminders(deadline_id: int | None = None, status_filter: str | None = None, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    if skip < 0 or not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="Invalid pagination values.")
    query = db.query(Reminder)
    if deadline_id is not None:
        query = query.filter(Reminder.deadline_id == deadline_id)
    if status_filter:
        query = query.filter(Reminder.status == status_filter)
    return query.order_by(Reminder.scheduled_at.asc()).offset(skip).limit(limit).all()


@router.patch("/{reminder_id}/status", response_model=ReminderResponse)
def update_reminder_status(reminder_id: int, payload: ReminderStatusUpdate, db: Session = Depends(get_db)):
    allowed = ("Scheduled", "Sent", "Cancelled", "Failed")
    if payload.status not in allowed:
        raise HTTPException(status_code=400, detail="Invalid reminder status.")
    item = db.get(Reminder, reminder_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Reminder not found.")
    item.status = payload.status
    item.sent_at = datetime.now(timezone.utc) if payload.status == "Sent" else item.sent_at
    db.commit()
    db.refresh(item)
    return item
