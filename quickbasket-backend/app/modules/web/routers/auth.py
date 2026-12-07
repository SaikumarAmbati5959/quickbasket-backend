
"""
Section 2 — Customer Authentication & Session Management
POST /auth/otp/request
POST /auth/otp/verify
POST /auth/refresh
POST /auth/logout
"""

import uuid
import random
import re
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func as safunc

from app.modules.web.config import settings
from app.modules.web.database import get_db
from app.modules.web.models import Customer, OTPChallenge, RefreshToken
from app.modules.web.schemas import (
    OTPRequestIn, OTPRequestOut, OTPVerifyIn, OTPVerifyOut,
    RefreshIn, RefreshOut, LogoutIn
)
from app.modules.web.security import (
    create_access_token, create_refresh_token,
    normalize_phone, generate_otp, api_error, get_optional_customer
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


# ─── Phone Number Validation ────────────────────────────────────────────────
def validate_phone_number(phone: str) -> str:
    """
    Accept:
        9876543210
        +919876543210

    Reject:
        987654321
        98765432101
        12345
        Empty values
        Alphabetic characters
    """

    if not phone:
        api_error(
            400,
            "VALIDATION_ERROR",
            "Phone number is required.",
            [{"field": "phone", "message": "Required."}]
        )

    phone = phone.strip()

    if not re.fullmatch(r"(?:\+91)?[0-9]{10}", phone):
        api_error(
            400,
            "VALIDATION_ERROR",
            "Phone number must contain exactly 10 digits, optionally prefixed with +91.",
            [{
                "field": "phone",
                "message": "Enter a valid 10-digit mobile number."
            }]
        )

    return normalize_phone(phone)


# ─── 2.1 POST /auth/otp/request ──────────────────────────────────────────────
@router.post("/otp/request", response_model=OTPRequestOut, status_code=200)
async def otp_request(
    body: OTPRequestIn,
    db: AsyncSession = Depends(get_db)
):
    # Validate phone before generating OTP
    phone = validate_phone_number(body.phone)

    now = datetime.now(timezone.utc)
    window_start = now - timedelta(seconds=settings.OTP_WINDOW_SECONDS)

    # Rate limit: max OTP_MAX_REQUESTS_PER_WINDOW per phone per window
    count_res = await db.execute(
        select(safunc.count()).select_from(OTPChallenge).where(
            OTPChallenge.phone == phone,
            OTPChallenge.expires_at >= window_start,
        )
    )
    request_count = count_res.scalar() or 0
    if request_count >= settings.OTP_MAX_REQUESTS_PER_WINDOW:
        api_error(
            429,
            "TOO_MANY_OTP_REQUESTS",
            f"Too many OTP requests. Please wait {settings.OTP_WINDOW_SECONDS // 60} minutes before retrying.",
        )

    otp = generate_otp()

    challenge = OTPChallenge(
        id=str(uuid.uuid4()),
        phone=phone,
        otp=otp,
        expires_at=now + timedelta(seconds=300),
        resend_after=now + timedelta(seconds=120),
        used=False,
        attempts=0,
    )

    db.add(challenge)
    await db.commit()

    # Production: send SMS via provider. Dev: print OTP to stdout.
    print(f"[OTP] {phone} → {otp} (challengeId={challenge.id})")

    return OTPRequestOut(
        challengeId=challenge.id,
        expiresInSeconds=300,
        resendAfterSeconds=120,
        ok=True,
    )


# ─── 2.2 POST /auth/otp/verify ───────────────────────────────────────────────
@router.post("/otp/verify", response_model=OTPVerifyOut, status_code=200)
async def otp_verify(
    body: OTPVerifyIn,
    db: AsyncSession = Depends(get_db)
):
    # Validate phone format
    submitted_phone = validate_phone_number(body.phone)

    result = await db.execute(
        select(OTPChallenge).where(
            OTPChallenge.id == body.challengeId,
            OTPChallenge.used == False
        )
    )

    challenge = result.scalar_one_or_none()

    if not challenge:
        api_error(
            400,
            "INVALID_CHALLENGE",
            "Challenge ID not found or already used."
        )

    now = datetime.now(timezone.utc)

    # Attempt limit: lock challenge after OTP_MAX_ATTEMPTS failed attempts
    if challenge.attempts >= settings.OTP_MAX_ATTEMPTS:
        api_error(
            429,
            "OTP_MAX_ATTEMPTS_EXCEEDED",
            "Too many failed OTP attempts. Please request a new OTP.",
        )

    if challenge.expires_at.replace(tzinfo=timezone.utc) < now:
        challenge.used = True
        await db.commit()

        api_error(
            400,
            "OTP_EXPIRED",
            "OTP has expired. Please request a new one."
        )

    # Verify phone
    if submitted_phone[-10:] != challenge.phone[-10:]:
        api_error(
            400,
            "PHONE_MISMATCH",
            "Phone number does not match the challenge."
        )

    # Verify OTP (allow "0000" in development)
    dev_bypass = settings.APP_ENV != "production" and body.code == "0000"
    if body.code != challenge.otp and not dev_bypass:
        # Increment attempt counter
        challenge.attempts = (challenge.attempts or 0) + 1
        await db.commit()
        api_error(
            400,
            "INVALID_OTP",
            "Incorrect OTP code."
        )

    challenge.used = True
    await db.commit()

    # Find or create customer
    result = await db.execute(
        select(Customer).where(Customer.phone == challenge.phone)
    )

    customer = result.scalar_one_or_none()

    if not customer:
        customer = Customer(
            id=str(uuid.uuid4()),
            phone=challenge.phone
        )

        db.add(customer)
        await db.flush()

    # Create tokens
    access_token = create_access_token(
        customer.id,
        customer.phone
    )

    refresh_token = create_refresh_token()

    refresh_record = RefreshToken(
        token=refresh_token,
        customer_id=customer.id,
        expires_at=now + timedelta(seconds=604800),
    )

    db.add(refresh_record)
    await db.commit()

    return OTPVerifyOut(
        accessToken=access_token,
        token=access_token,
        refreshToken=refresh_token,
        phone=customer.phone,
        customer={
            "id": customer.id,
            "phone": customer.phone,
            "name": customer.name,
            "email": customer.email
        },
    )


# ─── 2.3 POST /auth/refresh ───────────────────────────────────────────────────
@router.post("/refresh", response_model=RefreshOut, status_code=200)
async def refresh_tokens(
    body: RefreshIn,
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token == body.refreshToken
        )
    )

    record = result.scalar_one_or_none()

    if not record:
        api_error(
            401,
            "INVALID_REFRESH_TOKEN",
            "Refresh token not found or already revoked."
        )

    now = datetime.now(timezone.utc)

    if record.expires_at.replace(tzinfo=timezone.utc) < now:
        await db.delete(record)
        await db.commit()

        api_error(
            401,
            "REFRESH_TOKEN_EXPIRED",
            "Refresh token has expired."
        )

    customer_result = await db.execute(
        select(Customer).where(
            Customer.id == record.customer_id
        )
    )

    customer = customer_result.scalar_one_or_none()

    if not customer:
        api_error(
            401,
            "CUSTOMER_NOT_FOUND",
            "Customer not found."
        )

    # Rotate tokens — delete old refresh token and issue new pair
    await db.delete(record)

    new_access = create_access_token(
        customer.id,
        customer.phone
    )

    new_refresh = create_refresh_token()

    db.add(
        RefreshToken(
            token=new_refresh,
            customer_id=customer.id,
            expires_at=now + timedelta(seconds=604800),
        )
    )

    await db.commit()

    return RefreshOut(
        accessToken=new_access,
        refreshToken=new_refresh,
        expiresIn=3600,
    )


# ─── 2.4 POST /auth/logout ───────────────────────────────────────────────────
@router.post("/logout", status_code=200)
async def logout(
    body: LogoutIn,
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    if body.refreshToken:
        await db.execute(
            delete(RefreshToken).where(
                RefreshToken.token == body.refreshToken
            )
        )

    if customer:
        await db.execute(
            delete(RefreshToken).where(
                RefreshToken.customer_id == customer.id
            )
        )

    await db.commit()

    return {
        "success": True,
        "message": "Signed out successfully."
    }
