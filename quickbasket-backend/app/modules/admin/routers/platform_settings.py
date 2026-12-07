
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.database import get_db
from app.modules.admin.models.platform_setting import PlatformSetting
from app.modules.admin.models.user import User
from app.modules.admin.schemas.platform_settings import (
    PlatformSettingsPatchRequest,
    PlatformSettingUpdateRequest,
    GeneralSettingsUpdateRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/settings",
    tags=["Platform Settings"],
)

GENERAL_SETTING_KEYS = {
    "platform_name": "platformName",
    "support_email": "supportEmail",
    "currency": "currency",
    "merchant_applications_enabled": "merchantApplicationsEnabled",
}


def get_setting_value(db: Session, setting_key: str):
    setting = (
        db.query(PlatformSetting)
        .filter(PlatformSetting.setting_key == setting_key)
        .first()
    )
    return setting.setting_value if setting else None


def save_setting(
    db: Session,
    setting_key: str,
    setting_value,
    updated_by: int,
    description: str | None = None,
):
    setting = (
        db.query(PlatformSetting)
        .filter(PlatformSetting.setting_key == setting_key)
        .first()
    )

    now = datetime.now(timezone.utc)

    if setting:
        setting.setting_value = setting_value
        setting.updated_by = updated_by
        setting.updated_at = now

        if description is not None:
            setting.description = description
    else:
        setting = PlatformSetting(
            setting_key=setting_key,
            setting_value=setting_value,
            description=description,
            updated_by=updated_by,
            created_at=now,
            updated_at=now,
        )
        db.add(setting)

    return setting


# ---------------------------------------------------------
# GET ALL PLATFORM SETTINGS
# GET /settings
# ---------------------------------------------------------

@router.get("")
def get_all_settings(
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        settings_list = (
            db.query(PlatformSetting)
            .order_by(PlatformSetting.setting_key.asc())
            .all()
        )

        data = {
            setting.setting_key: setting.setting_value
            for setting in settings_list
        }

        return {
            "message": "Platform settings retrieved successfully",
            "data": data,
        }

    except SQLAlchemyError:
        logger.exception("Unable to retrieve platform settings")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve platform settings",
        )


# ---------------------------------------------------------
# PATCH PLATFORM SETTINGS
# PATCH /settings
# ---------------------------------------------------------

@router.patch("")
def update_platform_settings(
    payload: PlatformSettingsPatchRequest,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one setting must be provided",
        )

    try:
        for field, value in updates.items():
            setting_key = GENERAL_SETTING_KEYS[field]

            if field == "platform_name":
                value = value.strip()

            if field == "support_email" and value is not None:
                value = str(value).lower()

            save_setting(
                db=db,
                setting_key=setting_key,
                setting_value=value,
                updated_by=current_admin.user_id,
            )

        db.commit()

        return {
            "message": "Platform settings updated successfully",
            "data": {
                GENERAL_SETTING_KEYS[field]: value
                for field, value in updates.items()
            },
        }

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Platform settings update failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update platform settings",
        )


# ---------------------------------------------------------
# GET GENERAL SETTINGS
# GET /settings/general
# Declare before /{setting_key}
# ---------------------------------------------------------

@router.get("/general")
def get_general_settings(
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    try:
        data = {
            setting_key: get_setting_value(db, setting_key)
            for setting_key in GENERAL_SETTING_KEYS.values()
        }

        return {
            "message": "General settings retrieved successfully",
            "data": data,
        }

    except SQLAlchemyError:
        logger.exception("Unable to retrieve general settings")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve general settings",
        )


# ---------------------------------------------------------
# PUT GENERAL SETTINGS
# PUT /settings/general
# ---------------------------------------------------------

@router.put("/general")
def replace_general_settings(
    payload: GeneralSettingsUpdateRequest,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump()

    try:
        for field, value in updates.items():
            setting_key = GENERAL_SETTING_KEYS[field]

            if field == "platform_name":
                value = value.strip()

            if field == "support_email" and value is not None:
                value = str(value).lower()

            save_setting(
                db=db,
                setting_key=setting_key,
                setting_value=value,
                updated_by=current_admin.user_id,
            )

        db.commit()

        data = {
            GENERAL_SETTING_KEYS[field]: value
            for field, value in updates.items()
        }

        return {
            "message": "General settings updated successfully",
            "data": data,
        }

    except SQLAlchemyError:
        db.rollback()
        logger.exception("General settings replacement failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update general settings",
        )


# ---------------------------------------------------------
# GET INDIVIDUAL SETTING
# GET /settings/{setting_key}
# ---------------------------------------------------------

@router.get("/{setting_key}")
def get_setting(
    setting_key: str,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    setting = (
        db.query(PlatformSetting)
        .filter(PlatformSetting.setting_key == setting_key)
        .first()
    )

    if not setting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Platform setting not found",
        )

    return {
        "message": "Platform setting retrieved successfully",
        "data": {
            "settingId": setting.setting_id,
            "settingKey": setting.setting_key,
            "settingValue": setting.setting_value,
            "description": setting.description,
            "updatedBy": setting.updated_by,
            "updatedAt": setting.updated_at,
        },
    }


# ---------------------------------------------------------
# PUT INDIVIDUAL SETTING
# PUT /settings/{setting_key}
# ---------------------------------------------------------

@router.put("/{setting_key}")
def update_setting(
    setting_key: str,
    payload: PlatformSettingUpdateRequest,
    current_admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    setting = (
        db.query(PlatformSetting)
        .filter(PlatformSetting.setting_key == setting_key)
        .first()
    )

    if not setting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Platform setting not found",
        )

    try:
        setting.setting_value = payload.setting_value
        setting.updated_by = current_admin.user_id
        setting.updated_at = datetime.now(timezone.utc)

        if "description" in payload.model_fields_set:
            setting.description = payload.description

        db.commit()
        db.refresh(setting)

        return {
            "message": "Platform setting updated successfully",
            "data": {
                "settingId": setting.setting_id,
                "settingKey": setting.setting_key,
                "settingValue": setting.setting_value,
                "description": setting.description,
                "updatedBy": setting.updated_by,
                "updatedAt": setting.updated_at,
            },
        }

    except SQLAlchemyError:
        db.rollback()
        logger.exception("Individual platform setting update failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update platform setting",
        )
