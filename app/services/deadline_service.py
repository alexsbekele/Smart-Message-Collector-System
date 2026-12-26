from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.models.entities import Deadline


def decide_deadline(db: Session, deadline: Deadline, new_status: str):
    if deadline.status != "Pending":
        raise HTTPException(status_code=409, detail="Only pending deadlines can be decided.")
    deadline.status = new_status
    deadline.confirmed_at = datetime.now(timezone.utc) if new_status == "Confirmed" else None
    db.commit()
    db.refresh(deadline)
    return deadline
