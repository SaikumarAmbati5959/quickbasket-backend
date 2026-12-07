"""
Section 4 & 11.1, 11.2 — Customer Profile, Address Book, Shopping List & Active Location
GET    /customer/profile
PATCH  /customer/profile
GET    /customer/addresses
POST   /customer/addresses
PATCH  /customer/addresses/{addressId}
DELETE /customer/addresses/{addressId}
GET    /customer/shopping-list
PUT    /customer/shopping-list
GET    /customer/location
PUT    /customer/location
"""
import re
import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.modules.web.database import get_db
from app.modules.web.models import Address, ShoppingList, CustomerLocation, GuestLocation
from app.modules.web.schemas import (
    ProfileOut, ProfileUpdateIn, AddressOut, AddressIn, AddressPatchIn,
    ShoppingListOut, ShoppingListIn, LocationSetIn
)
from app.modules.web.security import get_current_customer, get_optional_customer, api_error
from app.modules.web.utils.store_resolver import resolve_store

router = APIRouter(prefix="/customer", tags=["Customer"])


def serialize_address(a: Address) -> dict:
    return {
        "id": a.id,
        "label": a.label,
        "recipient": a.recipient,
        "phone": a.phone,
        "line1": a.line1,
        "line2": a.line2,
        "landmark": a.landmark,
        "city": a.city,
        "state": a.state,
        "postalCode": a.postal_code,
        "lat": a.lat,
        "lng": a.lng,
        "placeId": a.place_id,
        "isDefault": a.is_default,
    }


# ─── 4.1 GET /customer/profile ────────────────────────────────────────────────
@router.get("/profile", response_model=ProfileOut)
async def get_profile(customer=Depends(get_current_customer)):
    return ProfileOut(
        id=customer.id,
        phone=customer.phone,
        name=customer.name,
        email=customer.email,
        createdAt=customer.created_at.isoformat(),
    )


# ─── 4.2 PATCH /customer/profile ─────────────────────────────────────────────
@router.patch("/profile", response_model=ProfileOut)
async def update_profile(
    body: ProfileUpdateIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    if body.name is not None:
        customer.name = body.name.strip()
    if body.email is not None:
        customer.email = body.email.strip()
    await db.commit()
    await db.refresh(customer)
    return ProfileOut(
        id=customer.id,
        phone=customer.phone,
        name=customer.name,
        email=customer.email,
        createdAt=customer.created_at.isoformat(),
    )


# ─── 4.3 GET /customer/addresses ─────────────────────────────────────────────
@router.get("/addresses")
async def list_addresses(
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Address).where(Address.customer_id == customer.id))
    return [serialize_address(a) for a in res.scalars().all()]


# ─── 4.4 POST /customer/addresses ────────────────────────────────────────────
@router.post("/addresses", status_code=201)
async def create_address(
    body: AddressIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    if body.isDefault:
        await db.execute(
            update(Address).where(Address.customer_id == customer.id).values(is_default=False)
        )

    addr = Address(
        id=f"addr_{uuid.uuid4().hex[:8]}",
        customer_id=customer.id,
        label=body.label,
        recipient=body.recipient.strip(),
        phone=body.phone,
        line1=body.line1.strip(),
        line2=body.line2,
        landmark=body.landmark,
        city=body.city.strip(),
        state=body.state.strip(),
        postal_code=body.postalCode,
        lat=body.lat,
        lng=body.lng,
        place_id=body.placeId,
        is_default=body.isDefault,
    )
    db.add(addr)
    await db.commit()
    await db.refresh(addr)
    return serialize_address(addr)


# ─── 4.5 PATCH /customer/addresses/{addressId} ───────────────────────────────
@router.patch("/addresses/{addressId}")
async def update_address(
    addressId: str,
    body: AddressPatchIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Address).where(Address.id == addressId, Address.customer_id == customer.id)
    )
    addr = res.scalar_one_or_none()
    if not addr:
        api_error(404, "ADDRESS_NOT_FOUND", "Address not found.")

    if body.isDefault:
        await db.execute(
            update(Address).where(Address.customer_id == customer.id).values(is_default=False)
        )

    mapping = {
        "label": "label", "recipient": "recipient", "phone": "phone",
        "line1": "line1", "line2": "line2", "landmark": "landmark",
        "city": "city", "state": "state", "postalCode": "postal_code",
        "lat": "lat", "lng": "lng", "placeId": "place_id", "isDefault": "is_default",
    }
    data = body.model_dump(exclude_unset=True)
    for k, col in mapping.items():
        if k in data:
            setattr(addr, col, data[k])

    await db.commit()
    await db.refresh(addr)
    return serialize_address(addr)


# ─── 4.6 DELETE /customer/addresses/{addressId} ──────────────────────────────
@router.delete("/addresses/{addressId}")
async def delete_address(
    addressId: str,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(Address).where(Address.id == addressId, Address.customer_id == customer.id)
    )
    addr = res.scalar_one_or_none()
    if not addr:
        api_error(404, "ADDRESS_NOT_FOUND", "Address not found.")

    await db.delete(addr)
    await db.commit()
    return {"success": True, "message": "Address removed."}


# ─── 4.7 GET /customer/shopping-list ─────────────────────────────────────────
@router.get("/shopping-list", response_model=ShoppingListOut)
async def get_shopping_list(
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ShoppingList).where(ShoppingList.customer_id == customer.id))
    sl = res.scalar_one_or_none()
    if not sl:
        return ShoppingListOut(
            rawText="",
            items=[],
            updatedAt=datetime.now(timezone.utc).isoformat(),
        )
    return ShoppingListOut(
        rawText=sl.raw_text,
        items=sl.items or [],
        updatedAt=sl.updated_at.isoformat(),
    )


# ─── 4.8 PUT /customer/shopping-list ─────────────────────────────────────────
@router.put("/shopping-list", response_model=ShoppingListOut)
async def put_shopping_list(
    body: ShoppingListIn,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    parsed_items = body.items
    if parsed_items is None:
        parsed_items = []
        for line in body.rawText.splitlines():
            clean = line.strip()
            if not clean:
                continue
            m = re.match(r"^(\d+)\s*(kg|g|l|ml|pc|pack|packet|litre)?\s*", clean, re.I)
            parsed_items.append({
                "text": clean,
                "quantity": int(m.group(1)) if m else 1,
                "unit": m.group(2) if m and m.group(2) else None,
                "checked": False,
            })

    res = await db.execute(select(ShoppingList).where(ShoppingList.customer_id == customer.id))
    sl = res.scalar_one_or_none()
    if not sl:
        sl = ShoppingList(
            id=str(uuid.uuid4()),
            customer_id=customer.id,
            raw_text=body.rawText,
            items=parsed_items,
        )
        db.add(sl)
    else:
        sl.raw_text = body.rawText
        sl.items = parsed_items

    await db.commit()
    await db.refresh(sl)
    return ShoppingListOut(
        rawText=sl.raw_text,
        items=sl.items or [],
        updatedAt=sl.updated_at.isoformat(),
    )


# ─── 11.1 GET /customer/location ─────────────────────────────────────────────
@router.get("/location")
async def get_active_location(
    x_guest_location_token: Optional[str] = Header(None),
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    if customer:
        res = await db.execute(
            select(CustomerLocation).where(CustomerLocation.customer_id == customer.id)
        )
        loc = res.scalar_one_or_none()
        if loc:
            return {"location": loc.data, "updatedAt": loc.updated_at.isoformat()}

        # Fallback to default saved address
        addr_res = await db.execute(
            select(Address).where(Address.customer_id == customer.id, Address.is_default == True)
        )
        addr = addr_res.scalar_one_or_none()
        if addr:
            store = await resolve_store(db, postal_code=addr.postal_code, lat=addr.lat, lng=addr.lng)
            return {
                "location": {
                    "source": "saved_address",
                    "addressId": addr.id,
                    "label": addr.label,
                    "line1": addr.line1,
                    "city": addr.city,
                    "state": addr.state,
                    "postalCode": addr.postal_code,
                    "lat": addr.lat,
                    "lng": addr.lng,
                    "serviceable": bool(store),
                    "activeStoreId": store.id if store else None,
                },
                "updatedAt": datetime.now(timezone.utc).isoformat(),
            }

    if x_guest_location_token:
        res = await db.execute(
            select(GuestLocation).where(GuestLocation.token == x_guest_location_token)
        )
        gl = res.scalar_one_or_none()
        if gl and gl.expires_at.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc):
            return {"location": gl.data, "updatedAt": gl.created_at.isoformat()}

    api_error(404, "NO_ACTIVE_LOCATION", "Customer/guest has not selected a location yet.")


# ─── 11.2 PUT /customer/location ─────────────────────────────────────────────
@router.put("/location")
async def set_active_location(
    body: LocationSetIn,
    x_guest_location_token: Optional[str] = Header(None),
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    has_coords = body.lat is not None and body.lng is not None
    if not body.addressId and not has_coords and not body.postalCode:
        api_error(400, "MISSING_LOCATION", "Must supply addressId, coordinates (lat & lng), or postalCode.")

    if has_coords and body.lat == 0 and body.lng == 0:
        api_error(422, "INVALID_COORDINATES", "Null Island (0, 0) coordinates rejected.")

    if body.postalCode and not re.match(r"^\d{6}$", body.postalCode):
        api_error(422, "INVALID_POSTAL_CODE", "postalCode must be 6 digits.")

    addr_obj = None
    if body.addressId:
        if not customer:
            api_error(401, "UNAUTHORIZED", "Authentication required to use addressId.")
        addr_res = await db.execute(select(Address).where(Address.id == body.addressId))
        addr_obj = addr_res.scalar_one_or_none()
        if not addr_obj:
            api_error(404, "ADDRESS_NOT_FOUND", "Address not found.")
        if addr_obj.customer_id != customer.id:
            api_error(403, "ADDRESS_OWNERSHIP_MISMATCH", "addressId belongs to another customer.")

    postal = body.postalCode or (addr_obj.postal_code if addr_obj else None)
    lat = body.lat if body.lat is not None else (addr_obj.lat if addr_obj else None)
    lng = body.lng if body.lng is not None else (addr_obj.lng if addr_obj else None)

    store = await resolve_store(db, postal_code=postal, lat=lat, lng=lng)

    loc_data = {
        "source": "saved_address" if addr_obj else ("coordinates" if has_coords else "postal_code"),
        "addressId": addr_obj.id if addr_obj else None,
        "label": body.label or (addr_obj.label if addr_obj else None),
        "line1": body.line1 or (addr_obj.line1 if addr_obj else None),
        "city": body.city or (addr_obj.city if addr_obj else None),
        "postalCode": postal,
        "lat": lat,
        "lng": lng,
        "serviceable": bool(store),
        "activeStoreId": store.id if store else None,
    }

    active_store_summary = (
        {"id": store.id, "name": store.name, "deliveryEstimate": store.delivery_estimate}
        if store else None
    )

    if customer:
        res = await db.execute(
            select(CustomerLocation).where(CustomerLocation.customer_id == customer.id)
        )
        cl = res.scalar_one_or_none()
        if cl:
            cl.data = loc_data
        else:
            db.add(CustomerLocation(customer_id=customer.id, data=loc_data))
        await db.commit()
        return {
            "location": loc_data,
            "serviceable": bool(store),
            "activeStore": active_store_summary,
            "servingMerchantCount": 1 if store else 0,
        }

    # Guest session
    token = x_guest_location_token or f"glt_{uuid.uuid4().hex[:12]}"
    res = await db.execute(select(GuestLocation).where(GuestLocation.token == token))
    gl = res.scalar_one_or_none()
    expires = datetime.now(timezone.utc) + timedelta(days=7)
    if gl:
        gl.data = loc_data
        gl.expires_at = expires
    else:
        db.add(GuestLocation(token=token, data=loc_data, expires_at=expires))
    await db.commit()

    return {
        "guestLocationToken": token,
        "location": loc_data,
        "serviceable": bool(store),
        "activeStore": active_store_summary,
        "servingMerchantCount": 1 if store else 0,
    }

