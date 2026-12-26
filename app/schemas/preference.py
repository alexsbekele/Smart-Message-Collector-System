from pydantic import BaseModel
from app.schemas.common import ORMModel


class PreferenceCreate(BaseModel):
    student_id: int
    category: str
    is_enabled: bool = True


class PreferenceUpdate(BaseModel):
    is_enabled: bool


class PreferenceResponse(ORMModel):
    preference_id: int
    student_id: int
    category: str
    is_enabled: bool
