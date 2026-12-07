
"""Store resolution utilities."""

import math
from typing import Optional

from sqlalchemy import select, func, exists
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.web.models import (
    Store,
    StoreDeliveryZone,
    StoreInventory,
    Product,
)


async def resolve_store(
    db: AsyncSession,
    store_id: Optional[str] = None,
    postal_code: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    address_id: Optional[str] = None,
    customer=None,
) -> Optional[Store]:
    """
    Resolve the nearest open and serviceable store.

    Resolution priority:
    1. Explicit storeId.
    2. Resolve coordinates from customer addressId.
    3. PostGIS active delivery polygon matching.
    4. Haversine fallback for stores without active polygons.
    5. Postal-code matching when coordinates are unavailable.
    """

    # --------------------------------------------------
    # 1. Explicit storeId
    # --------------------------------------------------
    if store_id:
        result = await db.execute(
            select(Store).where(
                Store.id == store_id,
                Store.is_open.is_(True),
            )
        )
        return result.scalar_one_or_none()

    # --------------------------------------------------
    # 2. addressId -> retrieve customer's saved address
    # --------------------------------------------------
    if address_id and customer:
        from app.modules.web.models import Address

        result = await db.execute(
            select(Address).where(
                Address.id == address_id,
                Address.customer_id == customer.id,
            )
        )

        addr = result.scalar_one_or_none()

        if addr:
            postal_code = postal_code or addr.postal_code

            lat = (
                lat
                if lat is not None
                else addr.lat
            )

            lng = (
                lng
                if lng is not None
                else addr.lng
            )

    # --------------------------------------------------
    # 3. Coordinate-based serviceability
    # --------------------------------------------------
    has_coords = lat is not None and lng is not None

    if has_coords:

        latitude = float(lat)
        longitude = float(lng)

        # Validate geographic coordinate ranges.
        if not (-90 <= latitude <= 90):
            return None

        if not (-180 <= longitude <= 180):
            return None

        # PostGIS point:
        # ST_MakePoint expects longitude first, latitude second.
        customer_point = func.ST_SetSRID(
            func.ST_MakePoint(
                longitude,
                latitude,
            ),
            4326,
        )

        # --------------------------------------------------
        # 3A. Check active delivery polygons.
        #
        # ST_Covers includes points on polygon boundaries.
        # EXISTS avoids duplicate Store rows when a store
        # has multiple matching delivery zones.
        # --------------------------------------------------
        matching_zone = exists(
            select(1).where(
                StoreDeliveryZone.store_id == Store.id,
                StoreDeliveryZone.is_active.is_(True),
                func.ST_Covers(
                    StoreDeliveryZone.boundary,
                    customer_point,
                ),
            )
        )

        store_point = func.ST_SetSRID(
            func.ST_MakePoint(
                Store.lng,
                Store.lat,
            ),
            4326,
        )

        polygon_result = await db.execute(
            select(Store)
            .where(
                Store.is_open.is_(True),
                matching_zone,
            )
            .order_by(
                func.ST_DistanceSphere(
                    store_point,
                    customer_point,
                )
            )
            .limit(1)
        )

        polygon_store = polygon_result.scalar_one_or_none()

        if polygon_store:
            return polygon_store

        # --------------------------------------------------
        # 3B. Haversine fallback.
        #
        # Only stores WITHOUT an active delivery polygon
        # are eligible for radius-based fallback.
        #
        # If a store has an active polygon, coordinates
        # outside that polygon must not be accepted just
        # because they fall inside its circular radius.
        # --------------------------------------------------
        has_active_zone = exists(
            select(1).where(
                StoreDeliveryZone.store_id == Store.id,
                StoreDeliveryZone.is_active.is_(True),
            )
        )

        fallback_result = await db.execute(
            select(Store).where(
                Store.is_open.is_(True),
                ~has_active_zone,
            )
        )

        fallback_stores = fallback_result.scalars().all()

        nearest_store = None
        min_distance = float("inf")

        for store in fallback_stores:

            distance = haversine(
                latitude,
                longitude,
                store.lat,
                store.lng,
            )

            radius = float(store.delivery_radius_km or 0)

            if distance <= radius and distance < min_distance:
                min_distance = distance
                nearest_store = store

        return nearest_store

    # --------------------------------------------------
    # 4. Postal-code matching.
    #
    # Used when coordinates are unavailable.
    # --------------------------------------------------
    if postal_code:

        result = await db.execute(
            select(Store).where(
                Store.is_open.is_(True)
            )
        )

        stores = result.scalars().all()

        for store in stores:

            store_postal_codes = [
                str(code)
                for code in (store.postal_codes or [])
            ]

            if str(postal_code) in store_postal_codes:
                return store

    return None


# ------------------------------------------------------
# Haversine distance calculation
# ------------------------------------------------------
def haversine(
    lat1,
    lon1,
    lat2,
    lon2,
) -> float:
    """
    Calculate distance between two geographic
    coordinates in kilometers.

    Supports float, int, and Decimal values.
    """

    lat1 = float(lat1)
    lon1 = float(lon1)
    lat2 = float(lat2)
    lon2 = float(lon2)

    earth_radius_km = 6371.0

    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a),
    )

    return earth_radius_km * c


# ------------------------------------------------------
# Store products
# ------------------------------------------------------
async def get_store_products(
    db: AsyncSession,
    store_id: str,
) -> list:
    """Return (Product, StoreInventory) rows for a store."""

    result = await db.execute(
        select(Product, StoreInventory)
        .join(
            StoreInventory,
            StoreInventory.product_id == Product.id,
        )
        .where(
            StoreInventory.store_id == store_id,
            Product.is_active.is_(True),
        )
    )

    return result.all()


# ------------------------------------------------------
# Product response serializer
# ------------------------------------------------------
def build_product_out(
    product: Product,
    inventory: Optional[StoreInventory] = None,
) -> dict:
    """Serialize a Product to response dictionary."""

    qty = (
        inventory.available_quantity
        if inventory
        else 0
    )

    price = (
        inventory.store_price
        if inventory and inventory.store_price
        else product.selling_price
    )

    return {
        "id": product.id,
        "name": product.name,
        "categoryId": product.category_id,
        "categoryName": (
            product.category.name
            if product.category
            else ""
        ),
        "subcategoryId": product.subcategory_id,
        "subcategoryName": (
            product.subcategory.name
            if product.subcategory
            else None
        ),
        "price": price,
        "sellingPrice": price,
        "mrp": product.mrp,
        "currency": product.currency,
        "unit": product.unit,
        "availableQuantity": qty,
        "imageUrl": product.image_url,
        "images": product.images or [],
        "imageAlt": product.image_alt,
        "imageMode": product.image_mode,
        "badge": product.badge,
        "description": product.description,
        "rating": product.rating,
        "reviewCount": product.review_count,
    }
