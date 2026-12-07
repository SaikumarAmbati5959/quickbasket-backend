"""
Section 11.3 & 11.4 — Location Resolution & Search
POST /location/reverse-geocode
GET  /location/search
"""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.web.database import get_db
from app.modules.web.schemas import ReverseGeocodeIn
from app.modules.web.security import api_error
from app.modules.web.utils.store_resolver import resolve_store

router = APIRouter(prefix="/location", tags=["Location"])


# ─── 11.3 POST /location/reverse-geocode ──────────────────────────────────────
@router.post("/reverse-geocode")
async def reverse_geocode(body: ReverseGeocodeIn, db: AsyncSession = Depends(get_db)):
    if body.lat == 0 or body.lng == 0:
        api_error(400, "INVALID_COORDINATES", "lat and lng must be non-zero finite numbers.")

    store = await resolve_store(db, lat=body.lat, lng=body.lng)

    # Approximate area resolution (mock geocoder, replace with Google Maps / Mapbox in prod)
    city = store.service_area.split("·")[0].strip() if store and store.service_area else "Bengaluru"
    postal = store.postal_codes[0] if store and store.postal_codes else "560102"

    return {
        "address": {
            "formattedAddress": f"27th Main Rd, Sector 1, {city}, Karnataka {postal}",
            "line1": "27th Main Rd, Sector 1",
            "line2": "HSR Layout" if postal == "560102" else city,
            "city": city,
            "state": "Andhra Pradesh" if postal.startswith("52") else "Karnataka",
            "postalCode": postal,
            "lat": body.lat,
            "lng": body.lng,
            "placeId": f"ChIJ_{postal}",
        },
        "serviceable": bool(store),
        "unavailableReason": None if store else "We don't deliver to this area yet.",
    }


# ─── 11.4 GET /location/search ───────────────────────────────────────────────
@router.get("/search")
async def search_location(
    query: str = Query(..., max_length=120),
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    limit: int = Query(5, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
):
    if len(query.strip()) < 3:
        api_error(400, "QUERY_TOO_SHORT", "query must be at least 3 non-whitespace characters.")

    q = query.strip().lower()
    known_places = [
        {
            "placeId": "ChIJ_hsr_01",
            "primaryText": "HSR Layout, Sector 1",
            "secondaryText": "Bengaluru, Karnataka 560102",
            "postalCode": "560102",
            "city": "Bengaluru",
            "state": "Karnataka",
            "lat": 12.9121,
            "lng": 77.6446,
        },
        {
            "placeId": "ChIJ_ind_01",
            "primaryText": "Indiranagar",
            "secondaryText": "Bengaluru, Karnataka 560038",
            "postalCode": "560038",
            "city": "Bengaluru",
            "state": "Karnataka",
            "lat": 12.9784,
            "lng": 77.6408,
        },
        {
            "placeId": "ChIJ_gnt_01",
            "primaryText": "Brodipet",
            "secondaryText": "Guntur, Andhra Pradesh 522001",
            "postalCode": "522001",
            "city": "Guntur",
            "state": "Andhra Pradesh",
            "lat": 16.3067,
            "lng": 80.4365,
        },
    ]

    matches = []
    for p in known_places:
        if (
            q in p["primaryText"].lower()
            or q in p["secondaryText"].lower()
            or q in p["postalCode"]
        ):
            store = await resolve_store(db, postal_code=p["postalCode"], lat=p["lat"], lng=p["lng"])
            matches.append({**p, "serviceable": bool(store)})

    return {"predictions": matches[:limit]}

