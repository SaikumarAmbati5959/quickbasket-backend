
"""
Section 5.1 & 5.2 — Module-scoped Coupons

GET  /coupons?module=GROCERY
POST /coupons/validate?module=GROCERY

Supported modules:
GROCERY
RESTAURANT
"""

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.web.database import get_db
from app.modules.web.models import Coupon, Product, StoreInventory
from app.modules.web.schemas import CouponValidateIn, CouponValidateOut
from app.modules.web.security import get_current_customer


router = APIRouter(prefix="/coupons", tags=["Coupons"])


# ---------------------------------------------------------
# MODULE VALIDATION
# ---------------------------------------------------------

def normalize_module(module: str) -> str:
    normalized = module.strip().upper()

    if normalized not in ("GROCERY", "RESTAURANT"):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "INVALID_BUSINESS_MODULE",
                "message": "module must be GROCERY or RESTAURANT."
            },
        )

    return normalized


# ---------------------------------------------------------
# 5.1 GET COUPONS
# GET /coupons?module=GROCERY
# ---------------------------------------------------------

@router.get("")
async def list_coupons(
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    module = normalize_module(module)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    res = await db.execute(
        select(Coupon).where(
            Coupon.business_module == module,
            Coupon.starts_at <= today,
            Coupon.ends_at >= today,
        )
    )

    coupons = res.scalars().all()

    return [
        {
            "businessModule": c.business_module,
            "code": c.code,
            "description": c.description,
            "discountType": c.discount_type,
            "value": c.value,
            "minOrderValue": c.min_order_value,
            "maxDiscount": c.max_discount,
            "startsAt": c.starts_at,
            "endsAt": c.ends_at,
        }
        for c in coupons
    ]


# ---------------------------------------------------------
# 5.2 VALIDATE COUPON
# POST /coupons/validate?module=GROCERY
# ---------------------------------------------------------

@router.post("/validate", response_model=CouponValidateOut)
async def validate_coupon(
    body: CouponValidateIn,
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    module = normalize_module(module)

    norm_code = body.code.strip().upper()

    # Coupon lookup is scoped to the selected module.
    res = await db.execute(
        select(Coupon).where(
            Coupon.code == norm_code,
            Coupon.business_module == module,
        )
    )

    coupon = res.scalar_one_or_none()

    if not coupon:
        return CouponValidateOut(
            valid=False,
            code=norm_code,
            discountAmount=0,
            reason=f"Coupon not found for {module.lower()}."
        )

    # Check coupon validity dates.
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if coupon.starts_at > today or coupon.ends_at < today:
        return CouponValidateOut(
            valid=False,
            code=coupon.code,
            discountAmount=0,
            reason="Coupon has expired or is not active yet.",
        )

    # -----------------------------------------------------
    # RESTAURANT PRICE VALIDATION
    # -----------------------------------------------------
    # Restaurant catalog tables are not yet connected to
    # this endpoint. Do not calculate Restaurant discounts
    # using Grocery Product and StoreInventory prices.
    # -----------------------------------------------------

    if module == "RESTAURANT":
        return CouponValidateOut(
            valid=False,
            code=coupon.code,
            discountAmount=0,
            reason=(
                "Restaurant coupon exists, but Restaurant "
                "catalog price validation is not configured yet."
            ),
        )

    # -----------------------------------------------------
    # GROCERY SUBTOTAL CALCULATION
    # -----------------------------------------------------

    subtotal = Decimal("0")

    for item in body.items:
        price = None

        # First preference: Store-specific price.
        if body.storeId:
            inv_res = await db.execute(
                select(StoreInventory).where(
                    StoreInventory.store_id == body.storeId,
                    StoreInventory.product_id == item.productId,
                )
            )

            inv = inv_res.scalar_one_or_none()

            if inv and inv.store_price is not None:
                price = Decimal(str(inv.store_price))

        # Fallback: Product selling price.
        if price is None:
            p_res = await db.execute(
                select(Product).where(
                    Product.id == item.productId
                )
            )

            prod = p_res.scalar_one_or_none()

            if prod:
                price = Decimal(str(prod.selling_price))

        if price is not None:
            subtotal += price * item.quantity

    # -----------------------------------------------------
    # MINIMUM ORDER VALUE
    # -----------------------------------------------------

    min_order = Decimal(str(coupon.min_order_value))

    if subtotal < min_order:
        diff = round(float(min_order - subtotal))

        return CouponValidateOut(
            valid=False,
            code=coupon.code,
            discountAmount=0,
            minOrderValue=float(min_order),
            reason=f"Add items worth ₹{diff}",
        )

    # -----------------------------------------------------
    # DISCOUNT CALCULATION
    # -----------------------------------------------------

    c_val = Decimal(str(coupon.value))

    if coupon.discount_type == "percentage":

        discount = (
            subtotal * c_val
        ) / Decimal("100")

        if coupon.max_discount is not None:
            discount = min(
                discount,
                Decimal(str(coupon.max_discount))
            )

    else:
        discount = c_val

    # Discount cannot exceed subtotal.
    discount = min(discount, subtotal)

    discount_f = round(float(discount), 2)

    payable_f = round(
        max(0.0, float(subtotal) - discount_f),
        2,
    )

    return CouponValidateOut(
        valid=True,
        code=coupon.code,
        discountType=coupon.discount_type,
        discountAmount=discount_f,
        payableSubtotal=payable_f,
        minOrderValue=float(min_order),
    )
