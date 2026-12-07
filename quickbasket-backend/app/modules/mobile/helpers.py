from datetime import datetime, timezone
import math
import os
from io import BytesIO
from sqlalchemy.orm import Session
from app.modules.mobile.config import settings
from app.modules.mobile.models import (
    Cart,
    CartItem,
    CouponUsage,
    Order,
    Product,
    ProductVariant,
    Promotion,
    Store,
    StoreInventory,
)


def money(amount: float) -> dict:
    return {"amount": f"{round(float(amount), 2):.2f}", "currency": "INR"}


def iso_z(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def current_season(dt: datetime | None = None) -> dict:
    dt = dt or datetime.now(timezone.utc)
    month = dt.month
    if 3 <= month <= 6:
        return {
            "id": "SUMMER",
            "title": "Summer specials",
            "tagline": "Cool drinks & fresh picks",
        }
    if 7 <= month <= 10:
        return {
            "id": "MONSOON",
            "title": "Monsoon specials",
            "tagline": "Hot snacks & rainy day essentials",
        }
    return {
        "id": "WINTER",
        "title": "Winter specials",
        "tagline": "Warm up with seasonal picks",
    }


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def find_serving_store(db: Session, latitude: float, longitude: float) -> Store | None:
    stores = db.query(Store).filter(Store.is_active == True).all()
    best = None
    best_dist = float("inf")
    for s in stores:
        dist = haversine_km(latitude, longitude, s.latitude, s.longitude)
        if dist <= s.service_radius_km and dist < best_dist:
            best = s
            best_dist = dist
    return best


def get_product_pricing(db: Session, product: Product, store_id: str | None = None) -> dict | None:
    variant = (
        db.query(ProductVariant)
        .filter(ProductVariant.product_id == product.id, ProductVariant.is_active == True)
        .first()
    )
    if not variant:
        return None
    price = variant.price
    mrp = variant.mrp
    stock = variant.stock
    max_qty = getattr(variant, "max_qty", 6) or 6

    if store_id:
        inv = (
            db.query(StoreInventory)
            .filter(
                StoreInventory.store_id == store_id,
                StoreInventory.product_id == product.id,
                StoreInventory.variant_id == variant.id,
                StoreInventory.is_active == True,
            )
            .first()
        )
        if inv:
            if inv.price is not None:
                price = inv.price
            if inv.mrp is not None:
                mrp = inv.mrp
            stock = inv.stock
            max_qty = inv.max_qty

    discount_percent = 0
    if mrp and mrp > price:
        discount_percent = round(((mrp - price) / mrp) * 100)

    low_stock_label = f"Only {stock} left" if 0 < stock <= 5 else None
    return {
        "variant": variant,
        "price": price,
        "mrp": mrp,
        "stock": stock,
        "in_stock": stock > 0,
        "max_qty": min(max_qty, stock) if stock > 0 else 0,
        "discount_percent": discount_percent,
        "low_stock_label": low_stock_label,
    }


def serialize_product_card(db: Session, product: Product, store_id: str | None = None) -> dict | None:
    pricing = get_product_pricing(db, product, store_id)
    if not pricing:
        return None
    variant = pricing["variant"]
    card = {
        "product_id": product.id,
        "name": product.name,
        "unit_label": variant.unit,
        "image_url": product.image_url or "",
        "price": money(pricing["price"]),
        "mrp": money(pricing["mrp"]),
        "discount_percent": pricing["discount_percent"],
        "in_stock": pricing["in_stock"],
        "max_qty": pricing["max_qty"],
    }
    if pricing["low_stock_label"]:
        card["low_stock_label"] = pricing["low_stock_label"]
    return card


def validate_coupon_for_cart(db: Session, user_id: str, code: str, item_total: float) -> tuple[Promotion | None, float, str | None, str | None]:
    normalized = code.strip().upper()
    promo = db.query(Promotion).filter(Promotion.code == normalized, Promotion.is_active == True).first()
    if not promo:
        return None, 0.0, "COUPON_INVALID", "Invalid coupon code"
    if promo.user_id and promo.user_id != user_id:
        return None, 0.0, "COUPON_INVALID", "Coupon is not valid for this account"
    if promo.expires_at:
        exp = promo.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            return None, 0.0, "COUPON_EXPIRED", "Coupon has expired"
    used = (
        db.query(CouponUsage)
        .filter(CouponUsage.promotion_id == promo.id, CouponUsage.user_id == user_id)
        .first()
    )
    if used:
        return None, 0.0, "COUPON_ALREADY_USED", "Coupon has already been used"
    if promo.first_order_only:
        prior_order = (
            db.query(Order)
            .filter(Order.user_id == user_id, Order.status != "cancelled")
            .first()
        )
        if prior_order:
            return None, 0.0, "COUPON_FIRST_ORDER_ONLY", "Coupon is valid on first order only"
    if item_total < promo.min_order_value:
        remaining = round(promo.min_order_value - item_total, 2)
        return (
            None,
            0.0,
            "COUPON_MIN_ORDER",
            f"Add Rs {remaining:.2f} more to use this coupon",
        )
    discount = (
        item_total * promo.value / 100.0
        if promo.discount_type == "percentage"
        else promo.value
    )
    if promo.max_discount is not None:
        discount = min(discount, promo.max_discount)
    discount = round(min(discount, item_total), 2)
    return promo, discount, None, None


def build_rich_cart_payload(db: Session, cart: Cart) -> dict:
    rows = db.query(CartItem).filter(CartItem.cart_id == cart.id).all()
    items = []
    item_total = 0.0
    item_mrp_total = 0.0
    warnings = []

    store = db.get(Store, cart.store_id) if cart.store_id else None
    eta_minutes = store.eta_minutes if store else 12

    for row in rows:
        p = db.get(Product, row.product_id)
        v = db.get(ProductVariant, row.variant_id)
        if not p or not v or not p.is_active or not v.is_active:
            continue
        pricing = get_product_pricing(db, p, cart.store_id)
        unit_price = pricing["price"] if pricing else v.price
        mrp = pricing["mrp"] if pricing else v.mrp
        in_stock = pricing["in_stock"] if pricing else (v.stock > 0)
        max_qty = pricing["max_qty"] if pricing else (v.max_qty if hasattr(v, "max_qty") else 6)

        line_total = round(unit_price * row.quantity, 2)
        item_total += line_total
        item_mrp_total += round(mrp * row.quantity, 2)

        items.append(
            {
                "product_id": p.id,
                "name": p.name,
                "quantity": row.quantity,
                "unit_price": money(unit_price),
                "line_total": money(line_total),
                "in_stock": in_stock,
                "max_qty": max_qty,
            }
        )

    item_total = round(item_total, 2)
    item_mrp_total = round(item_mrp_total, 2)
    mrp_saved = round(max(0.0, item_mrp_total - item_total), 2)

    delivery_fee = 0.0 if (item_total == 0 or item_total >= settings.free_delivery_min) else settings.delivery_fee
    handling_fee = 0.0 if item_total == 0 else settings.handling_fee

    coupon_obj = None
    coupon_discount = 0.0
    if cart.coupon_code:
        promo, discount, err_code, err_msg = validate_coupon_for_cart(db, cart.user_id, cart.coupon_code, item_total)
        if promo:
            coupon_discount = discount
            coupon_obj = {
                "code": promo.code,
                "discount": money(coupon_discount),
                "message": f"You saved Rs {int(coupon_discount) if coupon_discount.is_integer() else coupon_discount}",
            }
        else:
            cart.coupon_code = None
            db.flush()
            warnings.append({"code": err_code, "message": err_msg})

    to_pay = round(max(0.0, item_total - coupon_discount) + delivery_fee + handling_fee, 2)

    savings = []
    if mrp_saved > 0:
        savings.append({"type": "MRP_DISCOUNT", "label": "Saved on MRP", "amount": money(mrp_saved)})
    if coupon_discount > 0:
        savings.append({"type": "COUPON_DISCOUNT", "label": "Coupon savings", "amount": money(coupon_discount)})

    free_delivery_remaining = round(max(0.0, settings.free_delivery_min - item_total), 2)
    free_gift_remaining = round(max(0.0, settings.free_gift_min - item_total), 2)

    return {
        "store_id": cart.store_id,
        "address_id": cart.address_id,
        "eta_minutes": eta_minutes,
        "items": items,
        "bill": {
            "item_total": money(item_total),
            "item_mrp_total": money(item_mrp_total),
            "delivery_fee": money(delivery_fee),
            "handling_fee": money(handling_fee),
            "coupon_discount": money(coupon_discount),
            "to_pay": money(to_pay),
        },
        "savings": savings,
        "progress": {
            "free_delivery_remaining": money(free_delivery_remaining),
            "free_gift_remaining": money(free_gift_remaining),
            "free_gift_name": settings.free_gift_name,
        },
        "coupon": coupon_obj,
        "warnings": warnings,
    }


def save_sanitized_image(raw_bytes: bytes, dest_path: str, max_dim: int | None = None) -> None:
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    try:
        from PIL import Image, ImageOps

        with Image.open(BytesIO(raw_bytes)) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode in ("RGBA", "P") and dest_path.lower().endswith((".jpg", ".jpeg")):
                img = img.convert("RGB")
            if max_dim:
                img.thumbnail((max_dim, max_dim))
            clean_img = Image.new(img.mode, img.size)
            clean_img.putdata(list(img.getdata()))
            fmt = "PNG" if dest_path.lower().endswith(".png") else "JPEG"
            clean_img.save(dest_path, format=fmt, quality=88)
    except ImportError:
        with open(dest_path, "wb") as f:
            f.write(raw_bytes)
