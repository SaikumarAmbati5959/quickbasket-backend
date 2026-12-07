"""
Section 11.6 — Location-Based Category Visibility
GET /categories
"""
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.web.database import get_db
from app.modules.web.models import Category, Product, StoreInventory
from app.modules.web.security import get_optional_customer, api_error
from app.modules.web.utils.store_resolver import resolve_store

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("")
async def get_location_categories(
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    postalCode: Optional[str] = Query(None),
    storeId: Optional[str] = Query(None),
    addressId: Optional[str] = Query(None),
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    if not postalCode and not storeId and not addressId and (lat is None or lng is None):
        api_error(400, "LOCATION_PARAMETERS_MISSING", "Provide postalCode, storeId, addressId, or lat/lng.")

    store = await resolve_store(
        db, store_id=storeId, postal_code=postalCode, lat=lat, lng=lng, address_id=addressId, customer=customer
    )

    if not store:
        return {"serviceable": False, "storeId": None, "categories": []}

    inv_res = await db.execute(
        select(Product, StoreInventory)
        .join(StoreInventory, StoreInventory.product_id == Product.id)
        .where(
            StoreInventory.store_id == store.id,
            StoreInventory.available_quantity > 0,
            Product.is_active == True,
        )
    )
    rows = inv_res.all()

    cat_counts = {}
    sub_counts = {}
    for prod, _ in rows:
        cat_counts[prod.category_id] = cat_counts.get(prod.category_id, 0) + 1
        if prod.subcategory_id:
            sub_counts[prod.subcategory_id] = sub_counts.get(prod.subcategory_id, 0) + 1

    cat_res = await db.execute(
        select(Category).options(selectinload(Category.subcategories)).order_by(Category.sort_order)
    )
    categories_out = []
    for cat in cat_res.scalars().all():
        cnt = cat_counts.get(cat.id, 0)
        if cnt == 0:
            continue
        subs = [
            {"id": s.id, "name": s.name, "activeProductCount": sub_counts[s.id]}
            for s in cat.subcategories
            if sub_counts.get(s.id, 0) > 0
        ]
        categories_out.append({
            "id": cat.id,
            "name": cat.name,
            "activeProductCount": cnt,
            "subcategories": subs,
        })

    return {
        "serviceable": True,
        "storeId": store.id,
        "categories": categories_out,
    }

