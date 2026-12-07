"""
Section 3 & 4.9 & 11.5 — Storefront, Serviceability & Shopping List Match
GET  /storefront
GET  /storefront/serviceability
POST /storefront/shopping-list/match
"""
from typing import Optional
import re
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.modules.web.database import get_db
from app.modules.web.models import Store, Category, Subcategory, Product, StoreInventory, Banner
from app.modules.web.schemas import StorefrontOut, ServiceabilityOut, ShoppingListMatchIn
from app.modules.web.security import get_optional_customer, api_error
from app.modules.web.utils.store_resolver import resolve_store, get_store_products, build_product_out, haversine

router = APIRouter(prefix="/storefront", tags=["Storefront"])


# ─── 3.1 GET /storefront ──────────────────────────────────────────────────────
@router.get("", response_model=StorefrontOut)
async def get_storefront(
    storeId: Optional[str] = Query(None),
    addressId: Optional[str] = Query(None),
    postalCode: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    store = await resolve_store(
        db, store_id=storeId, postal_code=postalCode,
        lat=lat, lng=lng, address_id=addressId, customer=customer
    )

    if not store:
        reason = f"We don't deliver to {postalCode} yet." if postalCode else "We don't deliver to your location yet."
        return StorefrontOut(
            serviceable=False,
            unavailableReason=reason,
            store=None,
            banners=[],
            categories=[],
            products=[],
        )

    # Fetch inventory + products with category/subcategory loaded
    inv_result = await db.execute(
        select(Product, StoreInventory)
        .join(StoreInventory, StoreInventory.product_id == Product.id)
        .options(selectinload(Product.category), selectinload(Product.subcategory))
        .where(StoreInventory.store_id == store.id, Product.is_active == True)
    )
    rows = inv_result.all()
    products_out = [build_product_out(prod, inv) for prod, inv in rows]

    # Zone-based category visibility: hide categories with 0 in-stock items
    in_stock_cat_ids = {p["categoryId"] for p in products_out if p["availableQuantity"] > 0}
    in_stock_sub_ids = {p["subcategoryId"] for p in products_out if p["availableQuantity"] > 0 and p["subcategoryId"]}

    cat_result = await db.execute(
        select(Category).options(selectinload(Category.subcategories)).order_by(Category.sort_order)
    )
    all_cats = cat_result.scalars().all()

    categories_out = []
    for cat in all_cats:
        if cat.id not in in_stock_cat_ids:
            continue
        subs = [
            {"id": s.id, "name": s.name, "slug": s.slug}
            for s in cat.subcategories
            if s.id in in_stock_sub_ids
        ]
        categories_out.append({
            "id": cat.id,
            "name": cat.name,
            "slug": cat.slug,
            "description": cat.description,
            "imageUrl": cat.image_url,
            "imageMode": cat.image_mode,
            "subcategories": subs,
        })

    banner_result = await db.execute(
        select(Banner).where((Banner.store_id == store.id) | (Banner.store_id == None))
    )
    banners_out = [
        {
            "id": b.id,
            "imageUrl": b.image_url,
            "title": b.title,
            "subtitle": b.subtitle,
            "ctaLink": b.cta_link,
        }
        for b in banner_result.scalars().all()
    ]

    return StorefrontOut(
        serviceable=True,
        unavailableReason=None,
        store={
            "id": store.id,
            "name": store.name,
            "tagline": store.tagline,
            "serviceArea": store.service_area,
            "deliveryEstimate": store.delivery_estimate,
            "location": {"lat": store.lat, "lng": store.lng},
        },
        banners=banners_out,
        categories=categories_out,
        products=products_out,
    )


# ─── 3.6 / 11.5 GET /storefront/serviceability ────────────────────────────────
@router.get("/serviceability", response_model=ServiceabilityOut)
async def check_serviceability_get(
    postalCode: Optional[str] = Query(None),
    lat: Optional[float] = Query(None),
    lng: Optional[float] = Query(None),
    addressId: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    if not postalCode and not addressId and (lat is None or lng is None):
        api_error(400, "LOCATION_PARAMETERS_MISSING", "Provide postalCode, addressId, or lat and lng.")

    if postalCode and not re.match(r"^\d{6}$", postalCode):
        api_error(422, "INVALID_POSTAL_CODE", "postalCode must be 6 digits.")

    if lat is not None and lng is not None and (lat == 0 and lng == 0):
        api_error(422, "INVALID_COORDINATES", "Invalid coordinates (0, 0).")

    store = await resolve_store(
        db, postal_code=postalCode, lat=lat, lng=lng, address_id=addressId, customer=customer
    )

    if not store:
        return ServiceabilityOut(
            serviceable=False,
            unavailableReason=f"We don't deliver to {postalCode} yet." if postalCode else "No dark store covers this location yet.",
            store=None,
            primaryStore=None,
            servingMerchants=[],
        )

    dist = round(haversine(lat, lng, store.lat, store.lng), 2) if (lat is not None and lng is not None) else 1.0
    store_summary = {
        "id": store.id,
        "name": store.name,
        "deliveryEstimate": store.delivery_estimate,
        "serviceArea": store.service_area,
        "location": {"lat": store.lat, "lng": store.lng},
    }

    return ServiceabilityOut(
        serviceable=True,
        unavailableReason=None,
        store=store_summary,
        primaryStore=store_summary,
        servingMerchants=[{
            "merchantId": "QB-1001",
            "storeId": store.id,
            "storeName": store.name,
            "distanceKm": dist,
            "deliveryRadiusKm": store.delivery_radius_km,
            "deliveryEstimate": store.delivery_estimate,
            "deliveryFee": store.delivery_fee,
            "minOrderForFreeDelivery": store.min_order_free_delivery,
            "isOpen": store.is_open,
        }],
    )


# ─── 4.9 POST /storefront/shopping-list/match ────────────────────────────────
@router.post("/shopping-list/match")
async def match_shopping_list(
    body: ShoppingListMatchIn,
    db: AsyncSession = Depends(get_db),
):
    store = None
    if body.storeId:
        res = await db.execute(select(Store).where(Store.id == body.storeId))
        store = res.scalar_one_or_none()
    if not store:
        res = await db.execute(select(Store).where(Store.is_open == True))
        store = res.scalars().first()

    if store:
        inv_res = await db.execute(
            select(Product, StoreInventory)
            .join(StoreInventory, StoreInventory.product_id == Product.id)
            .options(selectinload(Product.category), selectinload(Product.subcategory))
            .where(StoreInventory.store_id == store.id, Product.is_active == True)
        )
        store_items = inv_res.all()
    else:
        store_items = []

    aliases = {
        "tamatar": "tomato", "pyaz": "onion", "atta": "wheat", "doodh": "milk",
        "aloo": "potato", "adrak": "ginger", "lahsun": "garlic", "chawal": "rice",
        "roti": "bread", "pav": "bread", "makkhan": "butter", "anda": "egg",
    }

    matched = []
    unmatched = []

    for line in body.lines:
        clean = line.strip()
        if not clean:
            continue
        lower = clean.lower()
        qty_match = re.match(r"^(\d+)\s*(?:kg|g|l|ml|pc|pack|packet|litre)?\s*", lower)
        detected_qty = int(qty_match.group(1)) if qty_match else 1
        term = re.sub(r"^\d+\s*(?:kg|g|l|ml|pc|pack|packet|litre)?\s*", "", lower).strip()

        for alias, eng in aliases.items():
            if alias in term:
                term = term.replace(alias, eng)
                break

        best_prod, best_inv = None, None
        alternatives = []
        for prod, inv in store_items:
            pname = prod.name.lower()
            if term and (term in pname or any(w in pname for w in term.split() if len(w) > 2)):
                if best_prod is None:
                    best_prod, best_inv = prod, inv
                else:
                    alternatives.append(build_product_out(prod, inv))

        if best_prod:
            matched.append({
                "rawText": line,
                "matchedProduct": build_product_out(best_prod, best_inv),
                "detectedQuantity": detected_qty,
                "confidence": 0.88,
                "alternatives": alternatives[:3],
            })
        else:
            unmatched.append({"rawText": line, "reason": "No matching product found in store inventory."})

    return {"matched": matched, "unmatched": unmatched}

