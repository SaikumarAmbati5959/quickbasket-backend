import os
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session
from app.modules.mobile.config import settings
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import save_sanitized_image
from app.modules.mobile.models import Address, User
from app.modules.mobile.security import current_customer, current_user

router = APIRouter()

MAX_DOOR_PHOTO_BYTES = 3 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png"}


def own_address(address_id: str, user: User, db: Session) -> Address:
    a = db.query(Address).filter(Address.id == address_id, Address.user_id == user.id).first()
    if not a:
        raise HTTPException(404, "Address not found")
    return a


def set_default(db: Session, user_id: str, selected_id: str) -> None:
    db.query(Address).filter(Address.user_id == user_id).update({"is_default": False})
    db.query(Address).filter(Address.id == selected_id, Address.user_id == user_id).update({"is_default": True})


@router.put("/addresses/{address_id}/default", tags=["Addresses"])
def default_address(address_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    own_address(address_id, user, db)
    set_default(db, user.id, address_id)
    db.commit()
    return {"success": True, "address_id": address_id}


@router.post("/customers/me/addresses/{address_id}/door-photo", tags=["Address Book & Location Helpers"])
async def upload_door_photo(
    address_id: str,
    file: UploadFile = File(...),
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    addr = own_address(address_id, user, db)
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(400, "Only JPEG or PNG images are allowed")
    raw = await file.read()
    if len(raw) > MAX_DOOR_PHOTO_BYTES:
        raise HTTPException(400, "Door photo must be <= 3 MB")

    ext = ALLOWED_IMAGE_TYPES[content_type]
    filename = f"{addr.id}{ext}"
    dest_path = os.path.join(settings.upload_dir, "doors", filename)
    save_sanitized_image(raw, dest_path, max_dim=1280)

    door_photo_url = f"{settings.cdn_base_url.rstrip('/')}/doors/{filename}"
    addr.door_photo_url = door_photo_url
    db.commit()

    return {"success": True, "door_photo_url": door_photo_url}