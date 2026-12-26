from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.entities import AcademicSource, Student, StudentSource
from app.schemas.source import SourceCreate, SourceResponse, SubscriptionCreate

router = APIRouter(prefix="/sources", tags=["Academic Sources"])


@router.post("/", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
def create_source(payload: SourceCreate, db: Session = Depends(get_db)):
    item = AcademicSource(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/", response_model=list[SourceResponse])
def list_sources(skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    if skip < 0 or not 1 <= limit <= 100:
        raise HTTPException(status_code=400, detail="Invalid pagination values.")
    return db.query(AcademicSource).order_by(AcademicSource.source_id).offset(skip).limit(limit).all()


@router.post("/subscriptions", status_code=status.HTTP_201_CREATED)
def subscribe(payload: SubscriptionCreate, db: Session = Depends(get_db)):
    if db.get(Student, payload.student_id) is None or db.get(AcademicSource, payload.source_id) is None:
        raise HTTPException(status_code=404, detail="Student or academic source not found.")
    item = StudentSource(**payload.model_dump())
    try:
        db.add(item)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Subscription already exists.")
    return {"message": "Subscription saved."}


@router.get("/{source_id}/students")
def source_students(source_id: int, db: Session = Depends(get_db)):
    if db.get(AcademicSource, source_id) is None:
        raise HTTPException(status_code=404, detail="Source not found.")
    rows = db.query(StudentSource).filter(StudentSource.source_id == source_id).all()
    return [{"student_id": row.student_id, "is_enabled": row.is_enabled} for row in rows]
