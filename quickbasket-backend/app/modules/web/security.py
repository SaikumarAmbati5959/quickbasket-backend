"""
Auth & security utilities — JWT, password hashing, dependency helpers.
"""
import uuid
import random
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, Header, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.web.config import settings
from app.modules.web.database import get_db
from app.modules.web.models import Customer, RefreshToken

bearer_scheme = HTTPBearer(auto_error=False)


# ─── Token creation ───────────────────────────────────────────────────────────
def create_access_token(customer_id: str, phone: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(seconds=settings.ACCESS_TOKEN_EXPIRE_SECONDS)
    payload = {"sub": customer_id, "phone": phone, "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token() -> str:
    return str(uuid.uuid4())


# ─── OTP generation ───────────────────────────────────────────────────────────
def generate_otp() -> str:
    return str(random.randint(1000, 9999))


def normalize_phone(phone: str) -> str:
    digits = "".join(c for c in phone if c.isdigit())
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    if len(digits) > 10:
        return f"+{digits}"
    return f"+91{digits}"


# ─── Current customer dependency (required) ───────────────────────────────────
async def get_current_customer(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Customer:
    if not creds:
        raise HTTPException(status_code=401, detail={
            "error": {"code": "UNAUTHORIZED", "message": "Bearer token required.", "details": []}
        })
    try:
        payload = jwt.decode(creds.credentials, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        customer_id: str = payload.get("sub")
        if not customer_id:
            raise JWTError()
    except JWTError:
        raise HTTPException(status_code=401, detail={
            "error": {"code": "INVALID_TOKEN", "message": "Malformed or expired token.", "details": []}
        })

    result = await db.execute(select(Customer).where(Customer.id == customer_id))
    customer = result.scalar_one_or_none()
    if not customer:
        raise HTTPException(status_code=401, detail={
            "error": {"code": "CUSTOMER_NOT_FOUND", "message": "Customer account not found.", "details": []}
        })
    return customer


# ─── Current customer dependency (optional) ───────────────────────────────────
async def get_optional_customer(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Optional[Customer]:
    if not creds:
        return None
    try:
        payload = jwt.decode(creds.credentials, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        customer_id: str = payload.get("sub")
        if not customer_id:
            return None
        result = await db.execute(select(Customer).where(Customer.id == customer_id))
        return result.scalar_one_or_none()
    except JWTError:
        return None


# ─── Rider key dependency ─────────────────────────────────────────────────────
def require_rider_key(x_rider_key: str = Header(...)):
    if x_rider_key != settings.RIDER_KEY:
        raise HTTPException(status_code=401, detail={
            "error": {"code": "UNAUTHORIZED", "message": "Invalid rider key.", "details": []}
        })


# ─── Admin key dependency ─────────────────────────────────────────────────────
def require_admin_key(x_admin_key: str = Header(...)):
    if x_admin_key != settings.ADMIN_KEY:
        raise HTTPException(status_code=401, detail={
            "error": {"code": "UNAUTHORIZED", "message": "Invalid admin key.", "details": []}
        })


# ─── Standard error helper ────────────────────────────────────────────────────
def api_error(status_code: int, code: str, message: str, details: list = None):
    raise HTTPException(status_code=status_code, detail={
        "error": {"code": code, "message": message, "details": details or []}
    })

