from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.entities import Deadline, Message
from app.schemas.deadline import DeadlineCreate, DeadlineDecision, DeadlineResponse
from app.services.deadline_service import decide_deadline

router = APIRouter(prefix="/deadlines", tags=["Deadlines"])


@router.post("/", response_model=DeadlineResponse, status_code=status.HTTP_201_CREATED)
def create_deadline(payload: DeadlineCreate, db: Session = Depends(get_db)):
    if db.get(Message, payload.message_id) is None:
        raise HTTPException(status_code=404, detail="Associated message not found.")
    item = Deadline(**payload.model_dump(), status="Pending")
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/", response_model=list[DeadlineResponse])
def list_deadlines(status_filter: str | None = None, message_id: int | None = None, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    if skip < 0 or not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="Invalid pagination values.")
    query = db.query(Deadline)
    if status_filter:
        if status_filter not in ("Pending", "Confirmed", "Rejected"):
            raise HTTPException(status_code=400, detail="Invalid status filter.")
        query = query.filter(Deadline.status == status_filter)
    if message_id is not None:
        query = query.filter(Deadline.message_id == message_id)
    return query.order_by(Deadline.due_at.asc()).offset(skip).limit(limit).all()


@router.get("/{deadline_id}", response_model=DeadlineResponse)
def get_deadline(deadline_id: int, db: Session = Depends(get_db)):
    item = db.get(Deadline, deadline_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Deadline not found.")
    return item


@router.patch("/{deadline_id}/decision", response_model=DeadlineResponse)
def update_deadline_decision(deadline_id: int, payload: DeadlineDecision, db: Session = Depends(get_db)):
    item = db.get(Deadline, deadline_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Deadline not found.")
    return decide_deadline(db, item, payload.status)
