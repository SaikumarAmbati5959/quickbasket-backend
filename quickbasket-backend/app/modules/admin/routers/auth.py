
import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.modules.admin.config import settings
from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.core.security import (
    create_access_token,
    create_refresh_token,
    create_password_reset_token,
    hash_password,
    hash_password_reset_token,
    hash_refresh_token,
    get_refresh_token_expiry,
    verify_password,
)
from app.modules.admin.database import get_db
from app.modules.admin.models.password_reset_token import PasswordResetToken
from app.modules.admin.models.refresh_session import RefreshSession
from app.modules.admin.models.user import User
from app.modules.admin.schemas.auth import (
    LoginRequest,
    LoginResponse,
    RefreshRequest,
    RefreshResponse,
    LogoutResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    PasswordMessageResponse,
)
from app.modules.admin.services.email_service import send_password_reset_email


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


# ---------------------------------------------------------
# ADMIN LOGIN
# ---------------------------------------------------------

@router.post("/login", response_model=LoginResponse)
def admin_login(
    login_data: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    user = (
        db.query(User)
        .filter(User.email == login_data.email)
        .first()
    )

    if not user or not verify_password(
        login_data.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is inactive",
        )

    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )

    access_token = create_access_token(
        user_id=user.user_id,
        role=user.role,
    )

    refresh_token = create_refresh_token()

    refresh_session = RefreshSession(
        user_id=user.user_id,
        token_hash=hash_refresh_token(refresh_token),
        expires_at=get_refresh_token_expiry(),
        created_at=datetime.now(timezone.utc),
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    try:
        db.add(refresh_session)
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create login session",
        )

    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        user_id=user.user_id,
        email=user.email,
        role=user.role,
        accessToken=access_token,
        refreshToken=refresh_token,
        admin={
            "id": user.user_id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
        },
)


# ---------------------------------------------------------
# GET CURRENT ADMIN PROFILE
# ---------------------------------------------------------

@router.get("/me")
def get_admin_profile(
    current_user: User = Depends(get_current_admin),
):
    return {
        "user_id": current_user.user_id,
        "email": current_user.email,
        "role": current_user.role,
        "is_active": current_user.is_active,
        "is_verified": current_user.is_verified,
        "created_at": current_user.created_at,
    }


# ---------------------------------------------------------
# CHANGE PASSWORD - AUTHENTICATED ADMIN
# ---------------------------------------------------------


@router.post(
    "/change-password",
    response_model=PasswordMessageResponse,
)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_admin),    
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    # Verify the supplied current password.
    if not verify_password(
        payload.current_password,
        current_user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

        # Prevent reuse of the current password.
    if verify_password(
        payload.new_password,
        current_user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from current password",
        )

    try:
        # Save the new permanent password.
        current_user.password_hash = hash_password(
            payload.new_password
        )

                # Revoke all active refresh sessions.
        db.query(RefreshSession).filter(
            RefreshSession.user_id == current_user.user_id,
            RefreshSession.revoked_at.is_(None),
        ).update(
            {"revoked_at": now},
            synchronize_session=False,
        )

        # Invalidate outstanding password reset tokens.
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == current_user.user_id,
            PasswordResetToken.used_at.is_(None),
        ).update(
            {"used_at": now},
            synchronize_session=False,
        )

        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to change password",
        )

    return PasswordMessageResponse(
        message="Password changed successfully. Please log in again."
    )



# ---------------------------------------------------------
# FORGOT PASSWORD - PUBLIC
# ---------------------------------------------------------

@router.post(
    "/forgot-password",
    response_model=PasswordMessageResponse,
)
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db),
):
    generic_message = (
        "If an eligible account exists, password reset instructions "
        "will be sent to the registered email address."
    )

    user = (
        db.query(User)
        .filter(
            User.email == payload.email,
            User.role == "admin",
            User.is_active.is_(True),
        )
        .first()
    )

    # Return the same response for unknown, inactive,
    # and non-admin accounts.
    if not user:
        return PasswordMessageResponse(message=generic_message)

    now = datetime.now(timezone.utc)

    raw_token = create_password_reset_token()
    token_hash = hash_password_reset_token(raw_token)

    reset_token = PasswordResetToken(
        user_id=user.user_id,
        token_hash=token_hash,
        expires_at=now + timedelta(
            minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES
        ),
        created_at=now,
    )

    try:
        # Invalidate previous unused reset tokens.
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.user_id,
            PasswordResetToken.used_at.is_(None),
        ).update(
            {"used_at": now},
            synchronize_session=False,
        )

        db.add(reset_token)
        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to process password reset request",
        )

    # Add the raw token to the frontend reset URL.
    separator = "&" if "?" in settings.PASSWORD_RESET_URL else "?"
    reset_url = (
        settings.PASSWORD_RESET_URL
        + separator
        + urlencode({"token": raw_token})
    )

    try:
        send_password_reset_email(
            recipient_email=user.email,
            reset_url=reset_url,
        )

    except Exception:
        logger.exception("Password reset email delivery failed")

        # Invalidate the token if email delivery fails.
        try:
            db.query(PasswordResetToken).filter(
                PasswordResetToken.token_id == reset_token.token_id,
                PasswordResetToken.used_at.is_(None),
            ).update(
                {"used_at": datetime.now(timezone.utc)},
                synchronize_session=False,
            )
            db.commit()
        except Exception:
            db.rollback()
            logger.exception(
                "Unable to invalidate undelivered password reset token"
            )

        # Do not reveal whether an account exists.
        return PasswordMessageResponse(message=generic_message)

    return PasswordMessageResponse(message=generic_message)


# ---------------------------------------------------------
# RESET PASSWORD - PUBLIC
# ---------------------------------------------------------

@router.post(
    "/reset-password",
    response_model=PasswordMessageResponse,
)
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    token_hash = hash_password_reset_token(payload.token)

    # Lock the token row to prevent concurrent token reuse.
    reset_token = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash)
        .with_for_update()
        .first()
    )

    if (
        not reset_token
        or reset_token.used_at is not None
        or reset_token.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token",
        )

    user = (
        db.query(User)
        .filter(User.user_id == reset_token.user_id)
        .with_for_update()
        .first()
    )

    if not user or not user.is_active or user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token",
        )

    if verify_password(
        payload.new_password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from current password",
        )

    try:
        user.password_hash = hash_password(
            payload.new_password
        )

        # Invalidate the current and all other outstanding reset tokens.
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.user_id,
            PasswordResetToken.used_at.is_(None),
        ).update(
            {"used_at": now},
            synchronize_session=False,
        )

        # Revoke all active refresh sessions.
        db.query(RefreshSession).filter(
            RefreshSession.user_id == user.user_id,
            RefreshSession.revoked_at.is_(None),
        ).update(
            {"revoked_at": now},
            synchronize_session=False,
        )

        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to reset password",
        )

    return PasswordMessageResponse(
        message="Password reset successfully. Please log in again."
    )


# ---------------------------------------------------------
# REFRESH ACCESS TOKEN
# ---------------------------------------------------------

@router.post("/refresh", response_model=RefreshResponse)
def refresh_access_token(
    payload: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    token_hash = hash_refresh_token(payload.refresh_token)

    session = (
        db.query(RefreshSession)
        .filter(RefreshSession.token_hash == token_hash)
        .with_for_update()
        .first()
    )

    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    if session.revoked_at is not None:
        db.query(RefreshSession).filter(
            RefreshSession.user_id == session.user_id,
            RefreshSession.revoked_at.is_(None),
        ).update(
            {"revoked_at": now},
            synchronize_session=False,
        )
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Please log in again.",
        )

    if session.expires_at <= now:
        session.revoked_at = now
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has expired. Please log in again.",
        )

    user = (
        db.query(User)
        .filter(User.user_id == session.user_id)
        .first()
    )

    if not user or not user.is_active or user.role != "admin":
        session.revoked_at = now
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin account is inactive or unavailable",
        )

    # Revoke the old refresh token.
    session.revoked_at = now

    new_access_token = create_access_token(
        user_id=user.user_id,
        role=user.role,
    )

    new_refresh_token = create_refresh_token()

    new_session = RefreshSession(
        user_id=user.user_id,
        token_hash=hash_refresh_token(new_refresh_token),
        expires_at=get_refresh_token_expiry(),
        created_at=now,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    try:
        db.add(new_session)
        db.commit()

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to refresh session",
        )

    return RefreshResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )


# ---------------------------------------------------------
# LOGOUT
# ---------------------------------------------------------

@router.post("/logout", response_model=LogoutResponse)
def logout(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
):
    token_hash = hash_refresh_token(payload.refresh_token)

    session = (
        db.query(RefreshSession)
        .filter(RefreshSession.token_hash == token_hash)
        .with_for_update()
        .first()
    )

    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    if session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()

    return LogoutResponse(
        message="Logged out successfully"
    )


# ---------------------------------------------------------
# LOGOUT ALL
# ---------------------------------------------------------

@router.post("/logout-all", response_model=LogoutResponse)
def logout_all(
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    db.query(RefreshSession).filter(
        RefreshSession.user_id == current_user.user_id,
        RefreshSession.revoked_at.is_(None),
    ).update(
        {"revoked_at": now},
        synchronize_session=False,
    )

    db.commit()

    return LogoutResponse(
        message="All active sessions logged out successfully"
    )
