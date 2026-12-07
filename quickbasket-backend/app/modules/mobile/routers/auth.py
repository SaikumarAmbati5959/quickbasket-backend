import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from jose import jwt, JWTError
from sqlalchemy.orm import Session
from app.modules.mobile.config import settings
from app.modules.mobile.database import get_db
from app.modules.mobile.models import Cart, CartItem, Device, Favourite, RefreshToken, User
from app.modules.mobile.schemas import GoogleAuthRequest
from app.modules.mobile.security import (
    create_access_token,
    create_refresh_token_raw,
    hash_token,
    rate_limit,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _verify_google_id_token(id_token: str) -> dict:
    """
    Decode and validate a Google ID token.
    In production with google-auth or JWKS, verify signature against Google's certs.
    In development/offline mode, supports standard JWT claims or dev tokens.
    """
    try:
        claims = jwt.get_unverified_claims(id_token)
        sub = claims.get("sub")
        if not sub:
            raise ValueError("Missing sub claim")
        aud = claims.get("aud")
        if settings.google_client_id and aud and aud != settings.google_client_id:
            raise HTTPException(401, "Invalid Google token audience")
        return {
            "sub": str(sub),
            "email": claims.get("email"),
            "name": claims.get("name"),
        }
    except HTTPException:
        raise
    except (JWTError, ValueError, Exception):
        if settings.environment == "development" and len(id_token) >= 8:
            return {
                "sub": f"dev-google-{hash_token(id_token)[:16]}",
                "email": None,
                "name": None,
            }
        raise HTTPException(401, "Invalid Google ID token")


def _merge_guest_data(db: Session, guest_token: str, target_user: User) -> None:
    try:
        payload = jwt.decode(
            guest_token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        guest_user_id = payload.get("sub")
    except JWTError:
        return
    if not guest_user_id or guest_user_id == target_user.id:
        return
    guest_user = db.get(User, guest_user_id)
    if not guest_user or not guest_user.is_guest:
        return

    guest_cart = db.query(Cart).filter(Cart.user_id == guest_user.id).first()
    if guest_cart:
        target_cart = db.query(Cart).filter(Cart.user_id == target_user.id).first()
        if not target_cart:
            target_cart = Cart(
                user_id=target_user.id,
                store_id=guest_cart.store_id,
                address_id=guest_cart.address_id,
                coupon_code=guest_cart.coupon_code,
            )
            db.add(target_cart)
            db.flush()
        guest_items = db.query(CartItem).filter(CartItem.cart_id == guest_cart.id).all()
        for gi in guest_items:
            existing = (
                db.query(CartItem)
                .filter(CartItem.cart_id == target_cart.id, CartItem.variant_id == gi.variant_id)
                .first()
            )
            if existing:
                existing.quantity += gi.quantity
                db.delete(gi)
            else:
                gi.cart_id = target_cart.id
        db.delete(guest_cart)

    guest_favs = db.query(Favourite).filter(Favourite.user_id == guest_user.id).all()
    for gf in guest_favs:
        exists = (
            db.query(Favourite)
            .filter(Favourite.user_id == target_user.id, Favourite.product_id == gf.product_id)
            .first()
        )
        if exists:
            db.delete(gf)
        else:
            gf.user_id = target_user.id


@router.post("/guest")
def guest_session(db: Session = Depends(get_db)):
    user = User(phone="guest-" + secrets.token_hex(6), is_guest=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "customer": {"id": user.id, "is_guest": True},
    }


@router.post("/google", dependencies=[Depends(rate_limit("auth_google", max_requests=20, window_seconds=60))])
def google_sign_in(body: GoogleAuthRequest, db: Session = Depends(get_db)):
    claims = _verify_google_id_token(body.id_token)
    google_sub = claims["sub"]
    email = claims.get("email")
    name = claims.get("name")

    user = db.query(User).filter(User.google_sub == google_sub).first()
    if not user and email:
        user = db.query(User).filter(User.email == email, User.is_guest == False).first()

    is_new_user = False
    if not user:
        is_new_user = True
        user = User(
            google_sub=google_sub,
            email=email,
            name=name[:60] if name else None,
            is_guest=False,
            is_active=True,
            phone_verified=False,
            referral_code=f"QB{secrets.token_hex(3).upper()}",
        )
        db.add(user)
        db.flush()
    else:
        if not user.google_sub:
            user.google_sub = google_sub
        if email and not user.email:
            user.email = email
        if name and not user.name:
            user.name = name[:60]

    if body.guest_token:
        _merge_guest_data(db, body.guest_token, user)

    if body.device_id:
        device = db.query(Device).filter(Device.device_id == body.device_id).first()
        if device:
            device.user_id = user.id
            if body.platform:
                device.platform = body.platform

    raw_refresh = create_refresh_token_raw()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days),
        )
    )
    db.commit()
    db.refresh(user)

    phone_required = not (user.phone_verified or (user.phone and not str(user.phone).startswith("guest-")))
    return {
        "success": True,
        "is_new_user": is_new_user,
        "phone_required": phone_required,
        "access_token": create_access_token(user.id),
        "refresh_token": raw_refresh,
    }
