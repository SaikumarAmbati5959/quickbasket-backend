
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.admin.config import settings
from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.core.security import (
    create_email_change_token,
    hash_email_change_token,
)
from app.modules.admin.database import get_db
from app.modules.admin.models.email_change_token import EmailChangeToken
from app.modules.admin.models.refresh_session import RefreshSession
from app.modules.admin.models.user import User
from app.modules.admin.schemas.profile import (
    AdminProfileResponse,
    AdminProfileUpdateRequest,
    AdminProfileReplaceRequest,
    AdminEmailChangeRequest,
    AdminEmailChangeResponse,
    AdminEmailVerifyRequest,
    AdminSessionResponse,
    AdminSessionRevokeResponse,
)
from app.modules.admin.services.email_service import (
    send_email_change_verification_email,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/profile",
    tags=["Admin Profile"],
)


def build_profile_response(user: User) -> AdminProfileResponse:
    return AdminProfileResponse(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        phone=user.phone,
        avatar_url=user.avatar_url,
        role=user.role,
        is_active=user.is_active,
        is_verified=user.is_verified,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


# ---------------------------------------------------------
# GET ADMIN PROFILE
# GET /profile
# ---------------------------------------------------------

@router.get(
    "",
    response_model=AdminProfileResponse,
)
def get_profile(
    current_user: User = Depends(get_current_admin),
):
    return build_profile_response(current_user)


# ---------------------------------------------------------
# PATCH ADMIN PROFILE
# PATCH /profile
# ---------------------------------------------------------

@router.patch(
    "",
    response_model=AdminProfileResponse,
)
def update_profile(
    payload: AdminProfileUpdateRequest,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one profile field must be provided",
        )

    if "name" in updates:
        if updates["name"] is None or not updates["name"].strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Name cannot be empty",
            )
        updates["name"] = updates["name"].strip()

    if "phone" in updates and updates["phone"] is not None:
        updates["phone"] = updates["phone"].strip() or None

    if "avatar_url" in updates and updates["avatar_url"] is not None:
        updates["avatar_url"] = updates["avatar_url"].strip() or None

    try:
        for field, value in updates.items():
            setattr(current_user, field, value)

        current_user.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(current_user)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The supplied phone number is already in use",
        )

    except Exception:
        db.rollback()
        logger.exception("Admin profile update failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update admin profile",
        )

    return build_profile_response(current_user)


# ---------------------------------------------------------
# PUT ADMIN PROFILE
# PUT /profile
# ---------------------------------------------------------

@router.put(
    "",
    response_model=AdminProfileResponse,
)
def replace_profile(
    payload: AdminProfileReplaceRequest,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        current_user.name = payload.name.strip()
        current_user.phone = (
            payload.phone.strip() if payload.phone else None
        )
        current_user.avatar_url = (
            payload.avatar_url.strip()
            if payload.avatar_url
            else None
        )
        current_user.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(current_user)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The supplied phone number is already in use",
        )

    except Exception:
        db.rollback()
        logger.exception("Admin profile replacement failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to replace admin profile",
        )

    return build_profile_response(current_user)


# ---------------------------------------------------------
# REQUEST EMAIL CHANGE
# PATCH /profile/email
# ---------------------------------------------------------

@router.patch(
    "/email",
    response_model=AdminEmailChangeResponse,
)
def request_email_change(
    payload: AdminEmailChangeRequest,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    new_email = str(payload.new_email).strip().lower()

    if new_email == current_user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New email is the same as the current email",
        )

    existing_user = (
        db.query(User)
        .filter(
            User.email == new_email,
            User.user_id != current_user.user_id,
        )
        .first()
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email address is already registered",
        )

    now = datetime.now(timezone.utc)

    pending_request = (
        db.query(EmailChangeToken)
        .filter(
            EmailChangeToken.new_email == new_email,
            EmailChangeToken.user_id != current_user.user_id,
            EmailChangeToken.used_at.is_(None),
            EmailChangeToken.expires_at > now,
        )
        .first()
    )

    if pending_request:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email address has a pending verification request",
        )

    raw_token = create_email_change_token()
    token_hash = hash_email_change_token(raw_token)

    email_token = EmailChangeToken(
        user_id=current_user.user_id,
        new_email=new_email,
        token_hash=token_hash,
        expires_at=now + timedelta(
            minutes=settings.EMAIL_CHANGE_TOKEN_EXPIRE_MINUTES
        ),
        created_at=now,
    )

    try:
        # Invalidate previous pending requests for this admin.
        db.query(EmailChangeToken).filter(
            EmailChangeToken.user_id == current_user.user_id,
            EmailChangeToken.used_at.is_(None),
        ).update(
            {"used_at": now},
            synchronize_session=False,
        )

        db.add(email_token)
        db.commit()
        db.refresh(email_token)

    except Exception:
        db.rollback()
        logger.exception("Unable to create email change request")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to process email change request",
        )

    separator = (
        "&"
        if "?" in settings.EMAIL_CHANGE_VERIFICATION_URL
        else "?"
    )

    verification_url = (
        settings.EMAIL_CHANGE_VERIFICATION_URL
        + separator
        + urlencode({"token": raw_token})
    )

    try:
        send_email_change_verification_email(
            recipient_email=new_email,
            verification_url=verification_url,
        )

    except Exception:
        logger.exception("Email change verification delivery failed")

        try:
            email_token.used_at = datetime.now(timezone.utc)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception(
                "Unable to invalidate undelivered email change token"
            )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to send verification email. Please try again.",
        )

    return AdminEmailChangeResponse(
        message=(
            "Verification email sent. Your email address will be "
            "updated after successful verification."
        )
    )


# ---------------------------------------------------------
# VERIFY NEW EMAIL
# POST /profile/email/verify
# ---------------------------------------------------------

@router.post(
    "/email/verify",
    response_model=AdminEmailChangeResponse,
)
def verify_email_change(
    payload: AdminEmailVerifyRequest,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    token_hash = hash_email_change_token(payload.token)

    email_token = (
        db.query(EmailChangeToken)
        .filter(
            EmailChangeToken.token_hash == token_hash,
            EmailChangeToken.user_id == current_user.user_id,
        )
        .with_for_update()
        .first()
    )

    if (
        not email_token
        or email_token.used_at is not None
        or email_token.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired email verification token",
        )

    existing_user = (
        db.query(User)
        .filter(
            User.email == email_token.new_email,
            User.user_id != current_user.user_id,
        )
        .first()
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email address is already registered",
        )

    try:
        current_user.email = email_token.new_email
        current_user.updated_at = now
        email_token.used_at = now

        # Invalidate any other pending email-change tokens.
        db.query(EmailChangeToken).filter(
            EmailChangeToken.user_id == current_user.user_id,
            EmailChangeToken.token_id != email_token.token_id,
            EmailChangeToken.used_at.is_(None),
        ).update(
            {"used_at": now},
            synchronize_session=False,
        )

        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email address is already registered",
        )

    except Exception:
        db.rollback()
        logger.exception("Email verification failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to verify email address",
        )

    return AdminEmailChangeResponse(
        message="Email address updated successfully",
    )


# ---------------------------------------------------------
# GET ACTIVE ADMIN SESSIONS
# GET /profile/sessions
# ---------------------------------------------------------

@router.get(
    "/sessions",
    response_model=list[AdminSessionResponse],
)
def get_active_sessions(
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    sessions = (
        db.query(RefreshSession)
        .filter(
            RefreshSession.user_id == current_user.user_id,
            RefreshSession.revoked_at.is_(None),
            RefreshSession.expires_at > now,
        )
        .order_by(RefreshSession.created_at.desc())
        .all()
    )

    return [
        AdminSessionResponse(
            session_id=session.session_id,
            ip_address=session.ip_address,
            user_agent=session.user_agent,
            created_at=session.created_at,
            expires_at=session.expires_at,
        )
        for session in sessions
    ]


# ---------------------------------------------------------
# REVOKE SPECIFIC ADMIN SESSION
# DELETE /profile/sessions/{session_id}
# ---------------------------------------------------------

@router.delete(
    "/sessions/{session_id}",
    response_model=AdminSessionRevokeResponse,
)
def revoke_admin_session(
    session_id: int,
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    session = (
        db.query(RefreshSession)
        .filter(
            RefreshSession.session_id == session_id,
            RefreshSession.user_id == current_user.user_id,
            RefreshSession.revoked_at.is_(None),
            RefreshSession.expires_at > now,
        )
        .with_for_update()
        .first()
    )

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Active session not found",
        )

    try:
        session.revoked_at = now
        db.commit()

    except Exception:
        db.rollback()
        logger.exception("Session revocation failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to revoke session",
        )

    return AdminSessionRevokeResponse(
        message="Session revoked successfully",
    )
