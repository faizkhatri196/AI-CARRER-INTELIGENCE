from fastapi import APIRouter, Depends
from typing import Dict, Any
from app.api.routes.auth import register_user, login_user, get_authenticated_user
from app.core.security import get_current_user
from app.models.schemas import UserRegister, UserLogin, TokenResponse

router = APIRouter(prefix="/api/v1/auth", tags=["v1-auth"])


@router.post("/register", response_model=TokenResponse)
async def v1_register(user: UserRegister):
    return await register_user(user)


@router.post("/login", response_model=TokenResponse)
async def v1_login(user: UserLogin):
    return await login_user(user)


@router.get("/me")
async def v1_me(current_user: Dict[str, Any] = Depends(get_current_user)):
    return await get_authenticated_user(current_user)
