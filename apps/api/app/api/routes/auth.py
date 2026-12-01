"""Auth routes: register, login, me (Sprint 2)."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.auth import create_token, hash_password, verify_password
from app.core.logging import new_trace_id, set_trace_id
from app.database.models.user import User
from app.db.session import get_session

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    full_name: str | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class AuthResponse(BaseModel):
    token: str
    username: str
    full_name: str | None
    user_id: int


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_session)) -> AuthResponse:
    set_trace_id(new_trace_id())
    existing = (await db.execute(select(User).where(User.username == req.username))).scalar_one_or_none()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")
    user = User(username=req.username, password_hash=hash_password(req.password), full_name=req.full_name)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return AuthResponse(
        token=create_token(user.id, user.username),
        username=user.username,
        full_name=user.full_name,
        user_id=user.id,
    )


@router.post("/login", response_model=AuthResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_session)) -> AuthResponse:
    set_trace_id(new_trace_id())
    user = (await db.execute(select(User).where(User.username == req.username))).scalar_one_or_none()
    if user is None or not verify_password(req.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
    return AuthResponse(
        token=create_token(user.id, user.username),
        username=user.username,
        full_name=user.full_name,
        user_id=user.id,
    )


@router.get("/me")
async def me(user: User = Depends(get_current_user)) -> dict:
    return {"user_id": user.id, "username": user.username, "full_name": user.full_name}
