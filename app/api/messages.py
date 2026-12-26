from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.entities import Message
from app.schemas.message import MessageCreate, MessageUpdate, MessageResponse

router = APIRouter(prefix="/messages", tags=["Messages"])


@router.post("/", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def create_message(payload: MessageCreate, db: Session = Depends(get_db)):
    item = Message(**payload.model_dump())
    try:
        db.add(item)
        db.commit()
        db.refresh(item)
        return item
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate external ID or invalid student/source reference.")


@router.get("/", response_model=list[MessageResponse])
def list_messages(student_id: int | None = None, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    if skip < 0 or not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="skip must be >= 0 and limit must be between 1 and 100.")
    query = db.query(Message)
    if student_id is not None:
        query = query.filter(Message.student_id == student_id)
    return query.order_by(Message.created_at.desc()).offset(skip).limit(limit).all()


@router.get("/{message_id}", response_model=MessageResponse)
def get_message(message_id: int, db: Session = Depends(get_db)):
    item = db.get(Message, message_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Message not found.")
    return item


@router.patch("/{message_id}", response_model=MessageResponse)
def update_message(message_id: int, payload: MessageUpdate, db: Session = Depends(get_db)):
    item = db.get(Message, message_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Message not found.")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_message(message_id: int, db: Session = Depends(get_db)):
    item = db.get(Message, message_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Message not found.")
    db.delete(item)
    db.commit()
