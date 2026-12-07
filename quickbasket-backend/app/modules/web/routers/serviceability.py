
"""
Section 11.5.1 — POST /serviceability/check

Supports:
- Postal-code serviceability
- Coordinate-based serviceability using PostGIS polygons
- Explicit storeId resolution
"""

import re

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.web.database import get_db
from app.modules.web.schemas import ServiceabilityCheckIn
from app.modules.web.security import api_error
from app.modules.web.utils.store_resolver import resolve_store


router = APIRouter(
    prefix="/serviceability",
    tags=["Serviceability"],
)


@router.post("/check")
async def check_serviceability_post(
    body: ServiceabilityCheckIn,
    db: AsyncSession = Depends(get_db),
):
    # --------------------------------------------------
    # 1. Check supplied location parameters
    # --------------------------------------------------
    has_latitude = body.latitude is not None
    has_longitude = body.longitude is not None

    has_coords = has_latitude and has_longitude

    # Latitude and longitude must be provided together.
    if has_latitude != has_longitude:
        api_error(
            422,
            "INCOMPLETE_COORDINATES",
            "Both latitude and longitude must be provided together.",
        )

    if not body.postalCode and not has_coords and not body.storeId:
        api_error(
            400,
            "LOCATION_PARAMETERS_MISSING",
            "At least one valid location input is required: "
            "postalCode, latitude & longitude, or storeId.",
        )

    # --------------------------------------------------
    # 2. Validate postal code
    # --------------------------------------------------
    if body.postalCode and not re.fullmatch(
        r"\d{6}",
        body.postalCode,
    ):
        api_error(
            422,
            "INVALID_POSTAL_CODE",
            "postalCode must be 6 digits.",
        )

    # --------------------------------------------------
    # 3. Validate geographic coordinates
    # --------------------------------------------------
    if has_coords:

        latitude = float(body.latitude)
        longitude = float(body.longitude)

        if not -90 <= latitude <= 90:
            api_error(
                422,
                "INVALID_LATITUDE",
                "Latitude must be between -90 and 90.",
            )

        if not -180 <= longitude <= 180:
            api_error(
                422,
                "INVALID_LONGITUDE",
                "Longitude must be between -180 and 180.",
            )

        if latitude == 0 and longitude == 0:
            api_error(
                422,
                "INVALID_COORDINATES",
                "Invalid coordinates (0, 0).",
            )

    # --------------------------------------------------
    # 4. Resolve serviceable store
    #
    # Coordinate requests use PostGIS polygon matching.
    # Existing postal-code and storeId resolution
    # are preserved by resolve_store().
    # --------------------------------------------------
    store = await resolve_store(
        db,
        store_id=body.storeId,
        postal_code=body.postalCode,
        lat=body.latitude,
        lng=body.longitude,
    )

    # --------------------------------------------------
    # 5. No serviceable store found
    # --------------------------------------------------
    if not store:
        if body.postalCode:
            unavailable_reason = (
                f"We don't deliver to {body.postalCode} yet."
            )
        else:
            unavailable_reason = (
                "No dark store serves this location yet."
            )

        return {
            "serviceable": False,
            "unavailableReason": unavailable_reason,
            "store": None,
        }

    # --------------------------------------------------
    # 6. Return serviceable store
    # --------------------------------------------------
    return {
        "serviceable": True,
        "unavailableReason": None,
        "store": {
            "id": store.id,
            "name": store.name,
            "deliveryEstimate": store.delivery_estimate,
            "serviceArea": store.service_area,
            "location": {
                "lat": store.lat,
                "lng": store.lng,
            },
        },
    }
