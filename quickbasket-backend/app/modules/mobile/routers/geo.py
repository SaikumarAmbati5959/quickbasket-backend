from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import find_serving_store, haversine_km
from app.modules.mobile.models import GeoCache, Neighbourhood, Store, User
from app.modules.mobile.security import current_user, rate_limit

router = APIRouter(prefix="/geo", tags=["Address Book & Location Helpers"])


@router.get("/reverse")
def reverse_geocode(
    latitude: float = Query(...),
    longitude: float = Query(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    rounded_lat = round(latitude, 3)  # ~111m / ~50m grid
    rounded_lng = round(longitude, 3)
    now_dt = datetime.now(timezone.utc)

    cached = (
        db.query(GeoCache)
        .filter(
            GeoCache.rounded_lat == rounded_lat,
            GeoCache.rounded_lng == rounded_lng,
        )
        .first()
    )
    if cached:
        exp = cached.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp > now_dt:
            return {
                "success": True,
                "area": cached.area,
                "city": cached.city,
                "pincode": cached.pincode,
                "formatted": cached.formatted,
                "serviceable": cached.serviceable,
            }

    store = find_serving_store(db, latitude, longitude)
    serviceable = store is not None
    area = store.name if store else "Hyderabad"
    city = "Hyderabad"
    pincode = "500034"

    neighbourhood = (
        db.query(Neighbourhood)
        .filter(Neighbourhood.is_active == True, Neighbourhood.is_serviceable == True)
        .first()
    )
    if neighbourhood:
        area = store.name if store else neighbourhood.name
        city = neighbourhood.city
        pincode = neighbourhood.postal_code or "500034"

    formatted = f"{area}, {city} {pincode}"
    expires_at = now_dt + timedelta(hours=24)

    if cached:
        cached.area = area
        cached.city = city
        cached.pincode = pincode
        cached.formatted = formatted
        cached.serviceable = serviceable
        cached.expires_at = expires_at
    else:
        db.add(
            GeoCache(
                rounded_lat=rounded_lat,
                rounded_lng=rounded_lng,
                area=area,
                city=city,
                pincode=pincode,
                formatted=formatted,
                serviceable=serviceable,
                expires_at=expires_at,
            )
        )
    db.commit()

    return {
        "success": True,
        "area": area,
        "city": city,
        "pincode": pincode,
        "formatted": formatted,
        "serviceable": serviceable,
    }


@router.get("/places/search", dependencies=[Depends(rate_limit("geo_places", max_requests=30, window_seconds=60))])
def search_places(
    q: str = Query(..., min_length=3),
    latitude: Optional[float] = Query(default=None),
    longitude: Optional[float] = Query(default=None),
    session_token: Optional[str] = Query(default=None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    q_lower = q.strip().lower()
    stores = db.query(Store).filter(Store.is_active == True).all()
    neighbourhoods = db.query(Neighbourhood).filter(Neighbourhood.is_active == True).all()

    candidates = []
    for s in stores:
        if q_lower in s.name.lower():
            candidates.append(
                {
                    "place_id": f"store_{s.id}",
                    "title": s.name,
                    "subtitle": "Hyderabad, Telangana",
                    "latitude": s.latitude,
                    "longitude": s.longitude,
                }
            )
    for n in neighbourhoods:
        if q_lower in n.name.lower() or q_lower in n.city.lower():
            candidates.append(
                {
                    "place_id": f"nb_{n.id}",
                    "title": n.name,
                    "subtitle": f"{n.city}, {n.state}",
                    "latitude": latitude if latitude is not None else 17.4126,
                    "longitude": longitude if longitude is not None else 78.4482,
                }
            )

    if latitude is not None and longitude is not None and len(candidates) > 1:
        candidates.sort(key=lambda c: haversine_km(latitude, longitude, c["latitude"], c["longitude"]))

    return {"success": True, "places": candidates[:8]}
