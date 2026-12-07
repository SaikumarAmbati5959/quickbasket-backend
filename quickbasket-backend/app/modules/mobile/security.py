from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import time
from collections import defaultdict
from threading import Lock
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.modules.mobile.config import settings
from app.modules.mobile.database import get_db
from app.modules.mobile.models import User

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer = HTTPBearer(auto_error=False)

_rate_lock = Lock()
_rate_buckets: dict[str, list[float]] = defaultdict(list)


def hash_value(value: str) -> str:
    return pwd.hash(value)


def verify_value(value: str, hashed: str) -> bool:
    return pwd.verify(value, hashed)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(user_id: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode(
        {"sub": user_id, "exp": exp, "type": "access"},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def create_refresh_token_raw() -> str:
    return "rt_" + secrets.token_urlsafe(32)


def _decode_user(credentials: HTTPAuthorizationCredentials | None, db: Session) -> User | None:
    if not credentials:
        return None
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        if payload.get("type") != "access":
            raise ValueError("wrong token type")
        user_id = payload.get("sub")
    except (JWTError, ValueError):
        raise HTTPException(401, "Invalid or expired access token")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "User is not active")
    return user


def current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(401, "Bearer token required")
    user = _decode_user(credentials, db)
    if not user:
        raise HTTPException(401, "Bearer token required")
    return user


def current_customer(user: User = Depends(current_user)) -> User:
    if user.is_guest:
        raise HTTPException(403, "Registered customer authentication required")
    return user


def optional_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
) -> User | None:
    return _decode_user(credentials, db)


def rate_limit(key_prefix: str, max_requests: int = 60, window_seconds: int = 60):
    def _dependency(request: Request):
        client_ip = request.client.host if request.client else "unknown"
        bucket_key = f"{key_prefix}:{client_ip}"
        now_ts = time.time()
        cutoff = now_ts - window_seconds
        with _rate_lock:
            timestamps = [t for t in _rate_buckets[bucket_key] if t > cutoff]
            if len(timestamps) >= max_requests:
                raise HTTPException(429, "Rate limit exceeded. Please try again later.")
            timestamps.append(now_ts)
            _rate_buckets[bucket_key] = timestamps

    return _dependency
