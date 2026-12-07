from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import (
    current_season,
    find_serving_store,
    iso_z,
    money,
    serialize_product_card,
)
from app.modules.mobile.models import (
    Address,
    Banner,
    Birthday,
    Category,
    Order,
    OrderItem,
    Product,
    SeasonalKit,
    SeasonalKitItem,
    Store,
    User,
)
from app.modules.mobile.security import current_user

router = APIRouter(tags=["Home Feed & Catalogue Discovery"])


@router.get("/home")
def get_home_feed(
    latitude: Optional[float] = Query(default=None),
    longitude: Optional[float] = Query(default=None),
    address_id: Optional[str] = Query(default=None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    lat = latitude
    lng = longitude
    if address_id:
        addr = db.query(Address).filter(Address.id == address_id, Address.user_id == user.id).first()
        if not addr:
            raise HTTPException(404, "Address not found")
        if addr.latitude is not None and addr.longitude is not None:
            lat = addr.latitude
            lng = addr.longitude

    if lat is None or lng is None:
        raise HTTPException(422, "latitude and longitude are required when address has no coordinates")

    season = current_season()
    store = find_serving_store(db, lat, lng)
    if not store:
        return {
            "success": True,
            "serviceable": False,
            "store_id": None,
            "eta_minutes": None,
            "season": season,
            "sections": [],
        }

    sections = []

    banners = (
        db.query(Banner)
        .filter(Banner.is_active == True)
        .order_by(Banner.sort_order.asc())
        .all()
    )
    sections.append(
        {
            "type": "BANNERS",
            "items": [
                {
                    "banner_id": b.id,
                    "image_url": b.image_url,
                    "action_type": b.action_type,
                    "action_value": b.action_value,
                }
                for b in banners
            ],
        }
    )

    categories = db.query(Category).filter(Category.is_active == True).all()
    sections.append(
        {
            "type": "CATEGORIES",
            "items": [
                {
                    "category_id": c.id,
                    "name": c.name,
                    "image_url": c.image_url or "",
                }
                for c in categories
            ],
        }
    )

    deals = (
        db.query(Product)
        .filter(Product.is_active == True, Product.is_deal_of_the_day == True)
        .limit(10)
        .all()
    )
    deal_items = [c for p in deals if (c := serialize_product_card(db, p, store.id))]
    ends_at = iso_z(deals[0].deal_ends_at) if deals and deals[0].deal_ends_at else None
    sections.append(
        {
            "type": "DEAL_OF_THE_DAY",
            "ends_at": ends_at,
            "items": deal_items,
        }
    )

    seasonal_prods = (
        db.query(Product)
        .filter(Product.is_active == True, Product.season_tag == season["id"])
        .limit(10)
        .all()
    )
    seasonal_items = [c for p in seasonal_prods if (c := serialize_product_card(db, p, store.id))]
    sections.append({"type": "SEASONAL", "items": seasonal_items})

    if not user.is_guest:
        recent_orders = (
            db.query(Order)
            .filter(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
            .limit(10)
            .all()
        )
        seen_pids = []
        for o in recent_orders:
            o_items = db.query(OrderItem).filter(OrderItem.order_id == o.id).all()
            for oi in o_items:
                if oi.product_id not in seen_pids:
                    seen_pids.append(oi.product_id)
        buy_again_items = []
        for pid in seen_pids[:10]:
            p = db.get(Product, pid)
            if p and p.is_active:
                card = serialize_product_card(db, p, store.id)
                if card:
                    buy_again_items.append(card)
        sections.append({"type": "BUY_AGAIN", "items": buy_again_items})

        now_dt = datetime.now(timezone.utc)
        today_bday = (
            db.query(Birthday)
            .filter(
                Birthday.user_id == user.id,
                Birthday.day == now_dt.day,
                Birthday.month == now_dt.month,
            )
            .first()
        )
        if today_bday:
            gift_prods = (
                db.query(Product)
                .filter(Product.is_active == True)
                .order_by(Product.popularity_score.desc())
                .limit(6)
                .all()
            )
            bday_items = [c for p in gift_prods if (c := serialize_product_card(db, p, store.id))]
            sections.append(
                {
                    "type": "BIRTHDAY",
                    "title": f"Wish {today_bday.name} a happy birthday!",
                    "items": bday_items,
                }
            )

    return {
        "success": True,
        "serviceable": True,
        "store_id": store.id,
        "eta_minutes": store.eta_minutes,
        "season": season,
        "sections": sections,
    }


@router.get("/seasonal")
def get_seasonal_store(
    store_id: str = Query(...),
    tab: Optional[str] = Query(default=None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    store = db.get(Store, store_id)
    if not store or not store.is_active:
        raise HTTPException(404, "Store not found")

    season = current_season()
    season_id = season["id"]

    query = db.query(Product).filter(
        Product.is_active == True,
        Product.season_tag == season_id,
    )
    if tab:
        query = query.filter(Product.seasonal_tab == tab)
    products = query.all()

    grouped: dict[str, list[dict]] = {}
    for p in products:
        tab_key = p.seasonal_tab or "FEATURED"
        card = serialize_product_card(db, p, store_id)
        if card:
            grouped.setdefault(tab_key, []).append(card)

    tab_labels = {
        "SOUPS": "Soups & warm drinks",
        "FEATURED": f"{season_id.title()} picks",
    }
    tabs = [
        {
            "tab": t_key,
            "label": tab_labels.get(t_key, t_key.replace("_", " ").title()),
            "items": items,
        }
        for t_key, items in grouped.items()
    ]

    kits_rows = (
        db.query(SeasonalKit)
        .filter(SeasonalKit.is_active == True, SeasonalKit.season_tag == season_id)
        .all()
    )
    kits = []
    for k in kits_rows:
        kit_items_rows = db.query(SeasonalKitItem).filter(SeasonalKitItem.kit_id == k.id).all()
        kit_items = []
        for ki in kit_items_rows:
            p = db.get(Product, ki.product_id)
            if p:
                kit_items.append({"product_id": p.id, "name": p.name, "quantity": ki.quantity})
        kits.append(
            {
                "product_id": k.id,
                "name": k.name,
                "price": money(k.price),
                "items": kit_items,
            }
        )

    return {
        "success": True,
        "season": season_id,
        "tabs": tabs,
        "kits": kits,
    }
