from datetime import datetime
from pydantic import BaseModel, EmailStr, Field
from app.schemas.common import ORMModel


class StudentCreate(BaseModel):
    full_name: str
    email: EmailStr
    password_hash: str = Field(min_length=1)


class StudentResponse(ORMModel):
    student_id: int
    full_name: str
    email: str
    is_active: bool
    created_at: datetime
