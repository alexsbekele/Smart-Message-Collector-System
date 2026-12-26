from datetime import datetime
from pydantic import BaseModel, EmailStr
from app.schemas.common import ORMModel


class AdministratorCreate(BaseModel):
    full_name: str
    email: EmailStr
    password_hash: str


class AdministratorResponse(ORMModel):
    administrator_id: int
    full_name: str
    email: str
    is_active: bool
    created_at: datetime
