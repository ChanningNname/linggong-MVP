from pydantic import BaseModel
from enum import Enum


class UserState(Enum):
    Active = "active"
    Disabled = "disabled"


class AuditBase:
    created_by: str


class UserCreate(BaseModel):
    name: str
    age: int | None = None


class UserService(AuditBase):
    cache_name = "users"

    def get_user(self, user_id: str) -> UserCreate:
        return UserCreate(name=user_id)
