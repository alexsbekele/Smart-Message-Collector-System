from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models.entities import Deadline, Reminder


def create_reminder(db: Session, deadline: Deadline, reminder_data):
    if deadline.status != "Confirmed":
        raise HTTPException(status_code=409, detail="Reminders can only be created for confirmed deadlines.")
    reminder = Reminder(**reminder_data.model_dump())
    db.add(reminder)
    db.commit()
    db.refresh(reminder)
    return reminder
