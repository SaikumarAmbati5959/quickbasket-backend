
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.core.security import hash_password
from app.modules.admin.database import get_db
from app.modules.admin.models.user import User
from app.modules.admin.schemas.admin_users import (
    AdminRegisterRequest,
    AdminRegisterResponse,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=AdminRegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_admin(
    payload: AdminRegisterRequest,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    # Check duplicate email.
    existing_user = (
        db.query(User)
        .filter(User.email == str(payload.email))
        .first()
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    # Create admin account.
    new_admin = User(
        name=payload.name.strip(),
        email=str(payload.email),
        password_hash=hash_password(payload.password),
        role="admin",
        is_active=True,
        is_verified=True,
    )

    try:
        db.add(new_admin)
        db.commit()
        db.refresh(new_admin)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to register admin",
        )

    return AdminRegisterResponse(
        message="Admin registered successfully",
        user_id=new_admin.user_id,
        name=new_admin.name,
        email=new_admin.email,
        role=new_admin.role,
        is_active=new_admin.is_active,
    )
