import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import iso_z, money
from app.modules.mobile.models import (
    GiftCard,
    GiftCardAttempt,
    Order,
    Promotion,
    Referral,
    ScratchCard,
    User,
    Wallet,
    WalletTransaction,
)
from app.modules.mobile.schemas import GiftCardRedeemRequest
from app.modules.mobile.security import current_customer

router = APIRouter(tags=["Wallet, Rewards, Gift Cards & Referral"])


def get_or_create_wallet(db: Session, user_id: str) -> Wallet:
    wallet = db.query(Wallet).filter(Wallet.user_id == user_id).first()
    if not wallet:
        wallet = Wallet(user_id=user_id, balance=0.0, expiring_amount=0.0)
        db.add(wallet)
        db.flush()
    return wallet


@router.get("/wallet")
def get_wallet(user: User = Depends(current_customer), db: Session = Depends(get_db)):
    wallet = get_or_create_wallet(db, user.id)
    db.commit()
    return {
        "success": True,
        "balance": money(wallet.balance),
        "expiring_soon": {
            "amount": money(wallet.expiring_amount),
            "expires_at": iso_z(wallet.expires_at),
        },
    }


@router.get("/wallet/transactions")
def get_wallet_transactions(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    q = (
        db.query(WalletTransaction)
        .filter(WalletTransaction.user_id == user.id)
        .order_by(WalletTransaction.created_at.desc())
    )
    total = q.count()
    rows = q.offset((page - 1) * limit).limit(limit).all()
    return {
        "success": True,
        "pagination": {"page": page, "limit": limit, "total": total},
        "transactions": [
            {
                "id": t.id,
                "type": t.type,
                "amount": money(t.amount),
                "title": t.title,
                "created_at": iso_z(t.created_at),
            }
            for t in rows
        ],
    }


@router.get("/rewards/scratch-cards")
def list_scratch_cards(
    status: Literal["UNSCRATCHED", "SCRATCHED", "ALL"] = Query(default="ALL"),
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    q = db.query(ScratchCard).filter(ScratchCard.user_id == user.id)
    if status in ("UNSCRATCHED", "SCRATCHED"):
        q = q.filter(ScratchCard.status == status)
    cards = q.order_by(ScratchCard.created_at.desc()).all()

    out = []
    for c in cards:
        if c.status == "UNSCRATCHED":
            out.append(
                {
                    "card_id": c.id,
                    "order_id": c.order_id,
                    "status": "UNSCRATCHED",
                    "expires_at": iso_z(c.expires_at),
                }
            )
        else:
            out.append(
                {
                    "card_id": c.id,
                    "status": "SCRATCHED",
                    "reward_type": c.reward_type,
                    "reward_value": money(c.reward_value),
                }
            )
    return {"success": True, "cards": out}


@router.post("/rewards/scratch-cards/{card_id}/scratch")
def scratch_card(
    card_id: str,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
):
    card = db.query(ScratchCard).filter(ScratchCard.id == card_id, ScratchCard.user_id == user.id).first()
    if not card:
        raise HTTPException(404, "Scratch card not found")

    order = db.get(Order, card.order_id)
    if order and order.status.upper() != "DELIVERED":
        raise HTTPException(409, "Scratch card unlocks after order is DELIVERED")

    if card.status == "SCRATCHED":
        msg = (
            f"Rs {int(card.reward_value) if float(card.reward_value).is_integer() else card.reward_value} added to QuickBasket Money"
            if card.reward_type == "CASHBACK"
            else f"Personal coupon {card.coupon_code} unlocked"
        )
        return {
            "success": True,
            "reward_type": card.reward_type,
            "reward_value": money(card.reward_value),
            "message": msg,
        }

    card.status = "SCRATCHED"
    card.scratched_at = datetime.now(timezone.utc)
    card.idempotency_key = idempotency_key

    if card.reward_type == "CASHBACK":
        wallet = get_or_create_wallet(db, user.id)
        wallet.balance = round(wallet.balance + card.reward_value, 2)
        db.add(
            WalletTransaction(
                wallet_id=wallet.id,
                user_id=user.id,
                type="CREDIT",
                amount=card.reward_value,
                title=f"Scratch card reward ({card.id[:8]})",
            )
        )
        msg = f"Rs {int(card.reward_value) if float(card.reward_value).is_integer() else card.reward_value} added to QuickBasket Money"
    else:
        code = card.coupon_code or f"QB-{secrets.token_hex(3).upper()}"
        card.coupon_code = code
        db.add(
            Promotion(
                code=code,
                description="Scratch card personal coupon",
                discount_type="flat",
                value=card.reward_value,
                min_order_value=0.0,
                user_id=user.id,
                is_active=True,
            )
        )
        msg = f"Personal coupon {code} unlocked"

    db.commit()
    return {
        "success": True,
        "reward_type": card.reward_type,
        "reward_value": money(card.reward_value),
        "message": msg,
    }


@router.post("/gift-cards/redeem")
def redeem_gift_card(
    body: GiftCardRedeemRequest,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    recent_failures = (
        db.query(GiftCardAttempt)
        .filter(
            GiftCardAttempt.user_id == user.id,
            GiftCardAttempt.success == False,
            GiftCardAttempt.created_at >= one_hour_ago,
        )
        .count()
    )
    if recent_failures >= 5:
        raise HTTPException(429, "Too many wrong gift card attempts. Locked for 1 hour.")

    code = body.code.strip().upper()
    gc = db.query(GiftCard).filter(GiftCard.code == code).first()
    if not gc or gc.is_redeemed:
        db.add(GiftCardAttempt(user_id=user.id, attempted_code=code, success=False))
        db.commit()
        if gc and gc.is_redeemed:
            raise HTTPException(409, "Gift card has already been redeemed")
        raise HTTPException(404, "Invalid gift card code")

    gc.is_redeemed = True
    gc.redeemed_by_user_id = user.id
    gc.redeemed_at = datetime.now(timezone.utc)

    wallet = get_or_create_wallet(db, user.id)
    wallet.balance = round(wallet.balance + gc.amount, 2)
    db.add(
        WalletTransaction(
            wallet_id=wallet.id,
            user_id=user.id,
            type="CREDIT",
            amount=gc.amount,
            title=f"Gift card redeemed ({gc.code})",
        )
    )
    db.add(GiftCardAttempt(user_id=user.id, attempted_code=code, success=True))
    db.commit()
    db.refresh(wallet)

    return {
        "success": True,
        "credited": money(gc.amount),
        "balance": money(wallet.balance),
    }


@router.get("/referral")
def get_referral(user: User = Depends(current_customer), db: Session = Depends(get_db)):
    if not user.referral_code:
        prefix = (user.name or "QB").replace(" ", "").upper()[:5] or "QB"
        user.referral_code = f"{prefix}{secrets.token_hex(2).upper()}"
        db.commit()
        db.refresh(user)

    refs = db.query(Referral).filter(Referral.referrer_id == user.id).all()
    completed = sum(1 for r in refs if r.status == "COMPLETED")
    pending = sum(1 for r in refs if r.status == "PENDING")
    earned = sum(r.reward_amount for r in refs if r.status == "COMPLETED")
    reward_per_referral = 50.0

    return {
        "success": True,
        "code": user.referral_code,
        "share_text": f"Get Rs 50 off your first QuickBasket order with code {user.referral_code}",
        "reward_per_referral": money(reward_per_referral),
        "completed": completed,
        "pending": pending,
        "earned": money(earned),
    }
