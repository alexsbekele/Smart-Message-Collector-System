from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.entities import Administrator
from app.schemas.administrator import AdministratorCreate, AdministratorResponse

router = APIRouter(prefix="/administrators", tags=["Administrators"])


@router.post("/", response_model=AdministratorResponse, status_code=status.HTTP_201_CREATED)
def create_administrator(payload: AdministratorCreate, db: Session = Depends(get_db)):
    item = Administrator(**payload.model_dump())
    try:
        db.add(item)
        db.commit()
        db.refresh(item)
        return item
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Administrator email may already exist.")


@router.get("/", response_model=list[AdministratorResponse])
def list_administrators(db: Session = Depends(get_db)):
    return db.query(Administrator).order_by(Administrator.administrator_id).all()
