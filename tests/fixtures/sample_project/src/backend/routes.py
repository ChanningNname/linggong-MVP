from fastapi import APIRouter
from .models import UserCreate

router = APIRouter()


@router.get("/users/{user_id}", response_model=UserCreate)
def get_user(user_id: str) -> UserCreate:
    return UserCreate(name=user_id)
