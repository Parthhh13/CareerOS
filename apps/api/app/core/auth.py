"""Authentication: password hashing + JWT tokens (Sprint 2)."""
import datetime as dt
from pathlib import Path

import bcrypt
import jwt

from app.core.config import get_settings

ALGORITHM = "HS256"
TOKEN_EXPIRE_DAYS = 30
_SECRET_FILE = Path(__file__).resolve().parents[2] / ".jwt_secret"


def get_secret() -> str:
    """JWT secret — persisted to apps/api/.jwt_secret (gitignored) so tokens survive restarts."""
    s = get_settings()
    if getattr(s, "jwt_secret", None):
        return s.jwt_secret
    if _SECRET_FILE.exists():
        return _SECRET_FILE.read_text().strip()
    import secrets

    secret = secrets.token_urlsafe(48)
    _SECRET_FILE.write_text(secret)
    return secret


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def create_token(user_id: int, username: str) -> str:
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": dt.datetime.now(dt.UTC) + dt.timedelta(days=TOKEN_EXPIRE_DAYS),
        "iat": dt.datetime.now(dt.UTC),
    }
    return jwt.encode(payload, get_secret(), algorithm=ALGORITHM)


def decode_token(token: str) -> dict | None:
    """Returns payload or None if invalid/expired."""
    try:
        return jwt.decode(token, get_secret(), algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
