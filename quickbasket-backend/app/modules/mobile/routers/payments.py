import hashlib
import hmac
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session
from app.modules.mobile.config import settings
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import money
from app.modules.mobile.models import Order, OrderItem, OrderStatusHistory, Payment, ProductVariant, User, Wallet
from app.modules.mobile.schemas import PaymentInitiateRequest, PaymentVerifyRequest
from app.modules.mobile.security import current_customer

router = APIRouter(prefix="/payments", tags=["Checkout & Payment (App Side)"])


@router.post("/initiate")
def initiate_payment(
    body: PaymentInitiateRequest,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    order = db.query(Order).filter(Order.id == body.order_id, Order.user_id == user.id).first()
    if not order:
        raise HTTPException(404, "Order not found")

    if order.status not in ("PENDING_PAYMENT", "pending_payment", "initiated", "confirmed"):
        raise HTTPException(409, "Order is not awaiting payment")

    existing = db.query(Payment).filter(Payment.order_id == order.id).first()
    if existing and existing.status in ("PENDING", "pending", "initiated"):
        if not existing.provider_order_id:
            existing.provider_order_id = f"order_{uuid.uuid4().hex[:14]}"
            existing.provider = "RAZORPAY"
            existing.status = "PENDING"
            existing.expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
            db.commit()
        return {
            "success": True,
            "payment_id": existing.id,
            "provider": existing.provider,
            "provider_order_id": existing.provider_order_id,
            "amount": money(existing.amount),
            "key": settings.razorpay_key_id,
            "prefill": {"phone": user.phone or "", "email": user.email or ""},
        }

    idem_existing = db.query(Payment).filter(Payment.idempotency_key == idempotency_key).first()
    if idem_existing:
        return {
            "success": True,
            "payment_id": idem_existing.id,
            "provider": idem_existing.provider,
            "provider_order_id": idem_existing.provider_order_id,
            "amount": money(idem_existing.amount),
            "key": settings.razorpay_key_id,
            "prefill": {"phone": user.phone or "", "email": user.email or ""},
        }

    payment = Payment(
        order_id=order.id,
        method=(body.method or order.payment_method or "UPI").upper(),
        amount=order.grand_total,
        status="PENDING",
        provider="RAZORPAY",
        provider_order_id=f"order_{uuid.uuid4().hex[:14]}",
        idempotency_key=idempotency_key,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)

    return {
        "success": True,
        "payment_id": payment.id,
        "provider": payment.provider,
        "provider_order_id": payment.provider_order_id,
        "amount": money(payment.amount),
        "key": settings.razorpay_key_id,
        "prefill": {"phone": user.phone or "", "email": user.email or ""},
    }


@router.post("/{payment_id}/verify")
def verify_payment(
    payment_id: str,
    body: PaymentVerifyRequest,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    order = db.query(Order).filter(Order.id == payment.order_id, Order.user_id == user.id).first()
    if not order:
        raise HTTPException(404, "Order not found")

    if payment.status == "SUCCESS":
        return {
            "success": True,
            "payment_status": "SUCCESS",
            "order_id": order.id,
            "order_status": "PAYMENT_CONFIRMED",
        }

    if payment.provider_order_id:
        expected_sig = hmac.new(
            settings.razorpay_key_secret.encode("utf-8"),
            f"{payment.provider_order_id}|{body.provider_payment_id}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        if settings.environment != "development" and not hmac.compare_digest(expected_sig, body.signature):
            raise HTTPException(400, "Invalid payment signature")

    payment.provider_payment_id = body.provider_payment_id
    payment.provider_reference = body.provider_payment_id
    payment.signature = body.signature
    payment.status = "SUCCESS"
    order.payment_status = "paid"
    order.status = "PAYMENT_CONFIRMED"
    db.add(OrderStatusHistory(order_id=order.id, status="PAYMENT_CONFIRMED", note="Payment verified"))
    db.commit()

    return {
        "success": True,
        "payment_status": "SUCCESS",
        "order_id": order.id,
        "order_status": "PAYMENT_CONFIRMED",
    }


@router.get("/{payment_id}/status")
def poll_payment_status(
    payment_id: str,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    order = db.query(Order).filter(Order.id == payment.order_id, Order.user_id == user.id).first()
    if not order:
        raise HTTPException(404, "Order not found")

    status_upper = payment.status.upper()
    if status_upper in ("PENDING", "INITIATED") and payment.expires_at:
        exp = payment.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            payment.status = "EXPIRED"
            order.payment_status = "expired"
            order.status = "cancelled"
            items = db.query(OrderItem).filter(OrderItem.order_id == order.id).all()
            for item in items:
                variant = db.get(ProductVariant, item.variant_id)
                if variant:
                    variant.stock += item.quantity
            db.add(OrderStatusHistory(order_id=order.id, status="cancelled", note="Payment expired; stock released"))
            db.commit()
            status_upper = "EXPIRED"

    resp = {"success": True, "payment_status": status_upper}
    if status_upper == "PENDING":
        resp["retry_after_seconds"] = 3
    return resp


@router.get("/methods")
def available_payment_methods(
    amount: Optional[float] = Query(default=None),
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    cod_enabled = True
    if amount is not None and amount > settings.cod_max_amount:
        cod_enabled = False
    if user.cod_refusals_count >= settings.max_cod_refusals:
        cod_enabled = False

    wallet = db.query(Wallet).filter(Wallet.user_id == user.id).first()
    wallet_balance = wallet.balance if wallet else 0.0

    return {
        "success": True,
        "methods": [
            {"method": "UPI", "enabled": True},
            {"method": "COD", "enabled": cod_enabled},
            {"method": "WALLET", "enabled": True, "balance": money(wallet_balance)},
        ],
    }
