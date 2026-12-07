from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from app.modules.mobile.database import get_db
from app.modules.mobile.helpers import (
    build_rich_cart_payload,
    find_serving_store,
    get_product_pricing,
    money,
    validate_coupon_for_cart,
)
from app.modules.mobile.models import Address, Cart, CartItem, Product, ProductVariant, User
from app.modules.mobile.schemas import CartAddressSet, CartCouponApply, CartItemCreate, CartItemUpdate
from app.modules.mobile.security import current_customer, current_user

router = APIRouter(prefix="/cart", tags=["Cart"])


def get_cart(user: User, db: Session) -> Cart:
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if not cart:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    return cart


@router.get("")
def read_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = get_cart(user, db)
    db.commit()
    return {"success": True, "cart": build_rich_cart_payload(db, c)}


@router.post("/items")
def add_item(body: CartItemCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Product, body.product_id)
    v = db.get(ProductVariant, body.variant_id)
    if not p or not v or v.product_id != p.id or (not p.is_active) or (not v.is_active):
        raise HTTPException(404, "Product or variant not found")
    c = get_cart(user, db)
    pricing = get_product_pricing(db, p, c.store_id)
    stock = pricing["stock"] if pricing else v.stock
    max_qty = pricing["max_qty"] if pricing else getattr(v, "max_qty", 6)

    row = db.query(CartItem).filter(CartItem.cart_id == c.id, CartItem.variant_id == v.id).first()
    new_qty = (row.quantity if row else 0) + body.quantity
    if stock < new_qty:
        raise HTTPException(409, "Insufficient stock")
    if max_qty and new_qty > max_qty:
        raise HTTPException(409, f"Maximum allowed quantity is {max_qty}")

    if row:
        row.quantity = new_qty
    else:
        db.add(CartItem(cart_id=c.id, product_id=p.id, variant_id=v.id, quantity=body.quantity))
    db.commit()
    db.refresh(c)
    return {"success": True, "cart": build_rich_cart_payload(db, c)}


@router.patch("/items/{product_id}")
def update_item(
    product_id: str,
    body: CartItemUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    c = get_cart(user, db)
    row = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == c.id,
            (CartItem.product_id == product_id) | (CartItem.id == product_id),
        )
        .first()
    )
    if not row:
        if body.quantity == 0:
            return {"success": True, "cart": build_rich_cart_payload(db, c)}
        raise HTTPException(404, "Cart item not found")

    if body.quantity == 0:
        db.delete(row)
        db.commit()
        return {"success": True, "cart": build_rich_cart_payload(db, c)}

    p = db.get(Product, row.product_id)
    v = db.get(ProductVariant, row.variant_id)
    pricing = get_product_pricing(db, p, c.store_id) if p else None
    stock = pricing["stock"] if pricing else v.stock
    max_qty = pricing["max_qty"] if pricing else getattr(v, "max_qty", 6)

    if stock < body.quantity:
        raise HTTPException(409, "Insufficient stock")
    if max_qty and body.quantity > max_qty:
        raise HTTPException(409, f"Maximum allowed quantity is {max_qty}")

    row.quantity = body.quantity
    db.commit()
    return {"success": True, "cart": build_rich_cart_payload(db, c)}


@router.delete("/items/{product_id}")
def remove_item(product_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = get_cart(user, db)
    rows = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == c.id,
            (CartItem.product_id == product_id) | (CartItem.id == product_id),
        )
        .all()
    )
    for row in rows:
        db.delete(row)
    db.commit()
    return {"success": True, "cart": build_rich_cart_payload(db, c)}


@router.put("/address")
def set_cart_address(
    body: CartAddressSet,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    addr = db.query(Address).filter(Address.id == body.address_id, Address.user_id == user.id).first()
    if not addr:
        raise HTTPException(404, "Address not found")

    c = get_cart(user, db)
    new_store = None
    if addr.latitude is not None and addr.longitude is not None:
        new_store = find_serving_store(db, addr.latitude, addr.longitude)
        if not new_store:
            raise HTTPException(409, "Address is outside serviceable area")

    if new_store and c.store_id and new_store.id != c.store_id:
        rows = db.query(CartItem).filter(CartItem.cart_id == c.id).all()
        unavailable = []
        for r in rows:
            p = db.get(Product, r.product_id)
            if p:
                pricing = get_product_pricing(db, p, new_store.id)
                if not pricing or not pricing["in_stock"]:
                    unavailable.append({"product_id": p.id, "name": p.name})
        if unavailable:
            return JSONResponse(
                status_code=409,
                content={
                    "success": False,
                    "error": {
                        "code": "STORE_CHANGED",
                        "message": "The new address is served by a different store and some items are unavailable",
                        "unavailable_items": unavailable,
                    },
                },
            )

    c.address_id = addr.id
    if new_store:
        c.store_id = new_store.id
    db.commit()
    db.refresh(c)
    return {"success": True, "cart": build_rich_cart_payload(db, c)}


@router.post("/coupon")
def apply_coupon(
    body: CartCouponApply,
    user: User = Depends(current_customer),
    db: Session = Depends(get_db),
):
    c = get_cart(user, db)
    cart_data = build_rich_cart_payload(db, c)
    item_total = float(cart_data["bill"]["item_total"]["amount"])

    promo, discount, err_code, err_msg = validate_coupon_for_cart(db, user.id, body.code, item_total)
    if err_code:
        raise HTTPException(400, detail={"code": err_code, "message": err_msg})

    c.coupon_code = promo.code
    db.commit()
    db.refresh(c)

    updated_cart = build_rich_cart_payload(db, c)
    return {
        "success": True,
        "coupon": {
            "code": promo.code,
            "discount": money(discount),
            "message": f"You saved Rs {int(discount) if discount.is_integer() else discount}",
        },
        "cart": updated_cart,
    }


@router.delete("/coupon")
def remove_coupon(user: User = Depends(current_customer), db: Session = Depends(get_db)):
    c = get_cart(user, db)
    c.coupon_code = None
    db.commit()
    db.refresh(c)
    return {"success": True, "cart": build_rich_cart_payload(db, c)}


@router.delete("")
def clear_cart(user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = get_cart(user, db)
    db.query(CartItem).filter(CartItem.cart_id == c.id).delete()
    c.coupon_code = None
    db.commit()
    return {"success": True, "message": "Cart cleared"}
