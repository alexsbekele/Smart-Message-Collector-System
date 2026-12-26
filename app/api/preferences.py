from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.entities import Student, StudentCategoryPreference
from app.schemas.preference import PreferenceCreate, PreferenceUpdate, PreferenceResponse

router = APIRouter(prefix="/preferences", tags=["Preferences"])


@router.post("/", response_model=PreferenceResponse, status_code=status.HTTP_201_CREATED)
def create_preference(payload: PreferenceCreate, db: Session = Depends(get_db)):
    if db.get(Student, payload.student_id) is None:
        raise HTTPException(status_code=404, detail="Student not found.")
    item = StudentCategoryPreference(**payload.model_dump())
    try:
        db.add(item)
        db.commit()
        db.refresh(item)
        return item
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Preference for this category already exists.")


@router.get("/", response_model=list[PreferenceResponse])
def list_preferences(student_id: int, db: Session = Depends(get_db)):
    return db.query(StudentCategoryPreference).filter(StudentCategoryPreference.student_id == student_id).all()


@router.patch("/{preference_id}", response_model=PreferenceResponse)
def update_preference(preference_id: int, payload: PreferenceUpdate, db: Session = Depends(get_db)):
    item = db.get(StudentCategoryPreference, preference_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Preference not found.")
    item.is_enabled = payload.is_enabled
    db.commit()
    db.refresh(item)
    return item
