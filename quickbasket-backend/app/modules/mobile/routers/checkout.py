from datetime import datetime, timedelta, timezone
import os
import uuid
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from sqlalchemy.orm import Session
from app.modules.mobile.config import settings
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import iso_z, money, save_sanitized_image, validate_coupon_for_cart
from app.modules.mobile.models import (
    Address,
    Cart,
    CartItem,
    CouponUsage,
    Order,
    OrderItem,
    OrderRating,
    OrderStatusHistory,
    Payment,
    Product,
    ProductVariant,
    Promotion,
    Refund,
    Upload,
    User,
)
from app.modules.mobile.schemas import CheckoutQuote, OrderCreate, PromoValidate, RatingCreate
from app.modules.mobile.security import current_customer, current_user

router = APIRouter(tags=["Promotions, checkout and orders"])

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_UPLOAD_TYPES = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def calculate(user, address_id, promo_code, db):
    address = db.query(Address).filter_by(id=address_id, user_id=user.id).first()
    if not address:
        raise HTTPException(404, "Delivery address not found")
    cart = db.query(Cart).filter_by(user_id=user.id).first()
    if not cart:
        raise HTTPException(400, "Cart is empty")
    rows = db.query(CartItem).filter_by(cart_id=cart.id).all()
    if not rows:
        raise HTTPException(400, "Cart is empty")
    subtotal = 0
    details = []
    for row in rows:
        p = db.get(Product, row.product_id)
        v = db.get(ProductVariant, row.variant_id)
        if not p or not v or (not p.is_active) or (not v.is_active):
            raise HTTPException(409, "Cart contains unavailable product")
        if v.stock < row.quantity:
            raise HTTPException(409, f"Insufficient stock for {p.name}")
        line = round(v.price * row.quantity, 2)
        subtotal += line
        details.append((row, p, v, line))
    discount = 0
    promo = None
    effective_code = promo_code or cart.coupon_code
    if effective_code:
        promo, discount, err_code, err_msg = validate_coupon_for_cart(db, user.id, effective_code, subtotal)
        if err_code and promo_code:
            raise HTTPException(400, err_msg)
    delivery = 0 if subtotal >= settings.free_delivery_min else settings.delivery_fee
    taxable = max(0, subtotal - discount)
    tax = round(taxable * settings.tax_rate / 100, 2)
    total = round(taxable + delivery + tax, 2)
    return (address, details, round(subtotal, 2), round(discount, 2), delivery, tax, total, promo, cart)


@router.post("/promotions/validate")
def validate_promo(body: PromoValidate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    promo = db.query(Promotion).filter_by(code=body.code.upper(), is_active=True).first()
    if not promo:
        return {"valid": False, "code": body.code.upper(), "discount_amount": 0, "reason": "Invalid promotion"}
    cart = db.query(Cart).filter_by(user_id=user.id).first()
    rows = db.query(CartItem).filter_by(cart_id=cart.id).all() if cart else []
    subtotal = sum((db.get(ProductVariant, r.variant_id).price * r.quantity for r in rows))
    if subtotal < promo.min_order_value:
        return {
            "valid": False,
            "code": promo.code,
            "discount_amount": 0,
            "min_order_value": promo.min_order_value,
            "reason": "Minimum order value not reached",
        }
    discount = subtotal * promo.value / 100 if promo.discount_type == "percentage" else promo.value
    if promo.max_discount is not None:
        discount = min(discount, promo.max_discount)
    return {
        "valid": True,
        "code": promo.code,
        "discount_type": promo.discount_type,
        "discount_amount": round(min(discount, subtotal), 2),
    }


@router.post("/checkout/quote")
def checkout_quote(body: CheckoutQuote, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _, _, subtotal, discount, delivery, tax, total, _, _ = calculate(user, body.address_id, body.promo_code, db)
    return {
        "subtotal": subtotal,
        "discount": discount,
        "delivery_fee": delivery,
        "tax": tax,
        "grand_total": total,
        "currency": "INR",
    }


@router.post("/orders", status_code=201)
def place_order(
    body: OrderCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    existing = db.query(Order).filter_by(idempotency_key=idempotency_key).first()
    if existing:
        if existing.user_id != user.id:
            raise HTTPException(409, "Idempotency key already used")
        return order_response(existing)
    try:
        address, details, subtotal, discount, delivery, tax, total, promo, cart = calculate(
            user, body.address_id, body.promo_code, db
        )
        order = Order(
            order_number="QK-" + datetime.now(timezone.utc).strftime("%Y%m%d") + "-" + uuid.uuid4().hex[:6].upper(),
            user_id=user.id,
            address_id=address.id,
            store_id=cart.store_id,
            status="confirmed" if body.payment_method == "cod" else "PENDING_PAYMENT",
            payment_method=body.payment_method,
            payment_status="pending" if body.payment_method == "cod" else "initiated",
            subtotal=subtotal,
            discount=discount,
            delivery_fee=delivery,
            tax=tax,
            grand_total=total,
            promo_code=promo.code if promo else None,
            idempotency_key=idempotency_key,
        )
        db.add(order)
        db.flush()
        for row, p, v, line in details:
            db.add(
                OrderItem(
                    order_id=order.id,
                    product_id=p.id,
                    variant_id=v.id,
                    product_name=p.name,
                    unit=v.unit,
                    unit_price=v.price,
                    quantity=row.quantity,
                    line_total=line,
                )
            )
            v.stock -= row.quantity
        if promo:
            db.add(CouponUsage(promotion_id=promo.id, user_id=user.id, order_id=order.id))
        db.add(OrderStatusHistory(order_id=order.id, status=order.status, note="Order placed"))
        db.add(
            Payment(
                order_id=order.id,
                method=body.payment_method,
                amount=total,
                status="pending" if body.payment_method == "cod" else "PENDING",
            )
        )
        db.query(CartItem).filter_by(cart_id=cart.id).delete()
        cart.coupon_code = None
        db.commit()
        db.refresh(order)
        return order_response(order)
    except Exception:
        db.rollback()
        raise


def order_response(o):
    return {
        "success": True,
        "data": {
            "id": o.id,
            "order_number": o.order_number,
            "status": o.status,
            "payment_status": o.payment_status,
            "grand_total": o.grand_total,
            "currency": "INR",
        },
    }


@router.get("/orders/{order_id}/payment")
def payment_status(order_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    o = db.query(Order).filter_by(id=order_id, user_id=user.id).first()
    if not o:
        raise HTTPException(404, "Order not found")
    p = db.query(Payment).filter_by(order_id=o.id).first()
    return {"order_id": o.id, "payment_method": p.method, "amount": p.amount, "payment_status": p.status}


@router.post("/orders/{order_id}/rating")
def rate_order(order_id: str, body: RatingCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    o = db.query(Order).filter_by(id=order_id, user_id=user.id).first()
    if not o:
        raise HTTPException(404, "Order not found")
    if o.status.lower() not in ("delivered", "completed"):
        raise HTTPException(409, "Only completed orders can be rated")
    if db.query(OrderRating).filter_by(order_id=o.id).first():
        raise HTTPException(409, "Order already rated")
    db.add(OrderRating(order_id=o.id, user_id=user.id, rating=body.rating, comment=body.comment))
    db.commit()
    return {"success": True, "message": "Rating submitted"}


@router.get("/orders/{order_id}/invoice", tags=["My Orders & After-Delivery"])
def download_invoice(order_id: str, user: User = Depends(current_customer), db: Session = Depends(get_db)):
    order = db.query(Order).filter_by(id=order_id, user_id=user.id).first()
    if not order:
        raise HTTPException(404, "Order not found")
    if order.status.upper() != "DELIVERED":
        raise HTTPException(409, "Invoice is available only after order is DELIVERED")

    expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    token = uuid.uuid4().hex[:12]
    invoice_url = order.invoice_url or f"{settings.cdn_base_url.rstrip('/')}/inv/{order.order_number}.pdf?sig={token}"
    return {
        "success": True,
        "invoice_url": invoice_url,
        "expires_at": iso_z(expires_at),
    }


@router.get("/orders/{order_id}/refunds", tags=["My Orders & After-Delivery"])
def get_order_refunds(order_id: str, user: User = Depends(current_customer), db: Session = Depends(get_db)):
    order = db.query(Order).filter_by(id=order_id, user_id=user.id).first()
    if not order:
        raise HTTPException(404, "Order not found")
    rows = (
        db.query(Refund)
        .filter(Refund.order_id == order.id, Refund.user_id == user.id)
        .order_by(Refund.created_at.desc())
        .all()
    )
    return {
        "success": True,
        "refunds": [
            {
                "refund_id": r.id,
                "amount": money(r.amount),
                "method": r.method,
                "status": r.status,
                "reason": r.reason,
                "created_at": iso_z(r.created_at),
                "expected_by": iso_z(r.expected_by),
            }
            for r in rows
        ],
    }


@router.post("/uploads", tags=["My Orders & After-Delivery"])
async def upload_image(
    file: UploadFile = File(...),
    purpose: str = Form(...),
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    if purpose != "ORDER_ISSUE":
        raise HTTPException(400, "Invalid upload purpose; expected ORDER_ISSUE")
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_UPLOAD_TYPES:
        raise HTTPException(400, "Unsupported image type")
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "File must be <= 5 MB")

    ext = ALLOWED_UPLOAD_TYPES[content_type]
    file_id = uuid.uuid4().hex[:12]
    filename = f"{file_id}{ext}"
    dest_path = os.path.join(settings.upload_dir, "issues", filename)
    save_sanitized_image(raw, dest_path)

    url = f"{settings.cdn_base_url.rstrip('/')}/u/{filename}"
    db.add(
        Upload(
            user_id=user.id,
            purpose=purpose,
            url=url,
            content_type=content_type,
            size_bytes=len(raw),
        )
    )
    db.commit()
    return {"success": True, "url": url}
