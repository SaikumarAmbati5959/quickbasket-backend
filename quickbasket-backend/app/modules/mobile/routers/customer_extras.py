from datetime import date, datetime
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import serialize_product_card
from app.modules.mobile.models import BackInStockAlert, Birthday, Favourite, Product, Store, User
from app.modules.mobile.schemas import BirthdayCreate, NotifyMeRequest
from app.modules.mobile.security import current_customer

router = APIRouter(tags=["Birthdays, Favourites & Back-in-Stock Alerts"])


def _user_today(user: User) -> date:
    tz_name = user.timezone or "Asia/Kolkata"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")
    return datetime.now(tz).date()


def _days_until_birthday(day: int, month: int, today: date) -> int:
    year = today.year
    for offset in (0, 1, 2, 3, 4):
        try:
            candidate = date(year + offset, month, day)
        except ValueError:
            continue
        if candidate >= today:
            return (candidate - today).days
    return 0


def _serialize_birthday(b: Birthday, today: date) -> dict:
    days_until = _days_until_birthday(b.day, b.month, today)
    return {
        "birthday_id": b.id,
        "name": b.name,
        "relation": b.relation,
        "day": b.day,
        "month": b.month,
        "is_today": days_until == 0,
        "days_until": days_until,
    }


@router.get("/customers/me/birthdays")
def list_birthdays(user: User = Depends(current_customer), db: Session = Depends(get_db)):
    today_dt = _user_today(user)
    rows = db.query(Birthday).filter(Birthday.user_id == user.id).all()
    today_list = []
    upcoming_list = []
    for b in rows:
        item = _serialize_birthday(b, today_dt)
        if item["is_today"]:
            today_list.append(item)
        elif 1 <= item["days_until"] <= 7:
            upcoming_list.append(item)
    upcoming_list.sort(key=lambda x: x["days_until"])
    return {"success": True, "today": today_list, "upcoming": upcoming_list}


@router.post("/customers/me/birthdays")
def add_birthday(
    body: BirthdayCreate,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    check_year = 2024 if (body.month == 2 and body.day == 29) else 2023
    try:
        date(check_year, body.month, body.day)
    except ValueError:
        raise HTTPException(422, "Invalid calendar date for day/month")

    count = db.query(Birthday).filter(Birthday.user_id == user.id).count()
    if count >= 50:
        raise HTTPException(409, "Maximum 50 birthdays allowed per customer")

    if body.relation == "SELF":
        existing_self = (
            db.query(Birthday)
            .filter(Birthday.user_id == user.id, Birthday.relation == "SELF")
            .first()
        )
        if existing_self:
            raise HTTPException(409, "Only one SELF birthday entry is allowed")

    b = Birthday(
        user_id=user.id,
        name=body.name.strip(),
        relation=body.relation,
        day=body.day,
        month=body.month,
        year=body.year,
        reminder_days_before=body.reminder_days_before,
    )
    db.add(b)
    db.commit()
    db.refresh(b)

    today_dt = _user_today(user)
    return {"success": True, "birthday": _serialize_birthday(b, today_dt)}


@router.delete("/customers/me/birthdays/{birthday_id}")
def delete_birthday(
    birthday_id: str,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    b = db.query(Birthday).filter(Birthday.id == birthday_id, Birthday.user_id == user.id).first()
    if not b:
        raise HTTPException(404, "Birthday not found")
    db.delete(b)
    db.commit()
    return {"success": True}


@router.get("/customers/me/favourites")
def list_customer_favourites(
    store_id: str = Query(...),
    page: int = Query(default=1, ge=1),
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)
    if not store or not store.is_active:
        raise HTTPException(404, "Store not found")

    limit = 20
    rows = (
        db.query(Favourite)
        .filter(Favourite.user_id == user.id)
        .order_by(Favourite.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    products = []
    for r in rows:
        p = db.get(Product, r.product_id)
        if p and p.is_active:
            card = serialize_product_card(db, p, store_id)
            if card:
                products.append(card)
    return {"success": True, "products": products}


@router.put("/customers/me/favourites/{product_id}")
def put_favourite(
    product_id: str,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    if not db.get(Product, product_id):
        raise HTTPException(404, "Product not found")
    row = (
        db.query(Favourite)
        .filter(Favourite.user_id == user.id, Favourite.product_id == product_id)
        .first()
    )
    if not row:
        db.add(Favourite(user_id=user.id, product_id=product_id))
        db.commit()
    return {"success": True, "is_favourite": True}


@router.delete("/customers/me/favourites/{product_id}")
def delete_customer_favourite(
    product_id: str,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    db.query(Favourite).filter(Favourite.user_id == user.id, Favourite.product_id == product_id).delete()
    db.commit()
    return {"success": True, "is_favourite": False}


@router.post("/products/{product_id}/notify-me")
def back_in_stock_notify_me(
    product_id: str,
    body: NotifyMeRequest,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    if not db.get(Product, product_id):
        raise HTTPException(404, "Product not found")
    if not db.get(Store, body.store_id):
        raise HTTPException(404, "Store not found")

    existing = (
        db.query(BackInStockAlert)
        .filter(
            BackInStockAlert.user_id == user.id,
            BackInStockAlert.product_id == product_id,
            BackInStockAlert.store_id == body.store_id,
        )
        .first()
    )
    if existing:
        existing.is_active = True
    else:
        db.add(
            BackInStockAlert(
                user_id=user.id,
                product_id=product_id,
                store_id=body.store_id,
                is_active=True,
            )
        )
    db.commit()
    return {"success": True, "subscribed": True}
