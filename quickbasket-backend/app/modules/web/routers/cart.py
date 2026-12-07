
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.web.database import get_db
from app.modules.web.models import Product, StoreInventory, Cart, CartItem
from app.modules.web.schemas import ValidateLocationIn
from app.modules.web.security import (
    get_optional_customer,
    get_current_customer,
    api_error,
)
from app.modules.web.utils.store_resolver import resolve_store


router = APIRouter(prefix="/cart", tags=["Cart"])


# ---------------------------------------------------------
# REQUEST SCHEMAS
# ---------------------------------------------------------

class CartItemAddIn(BaseModel):
    itemId: str = Field(..., min_length=1)
    quantity: int = Field(default=1, ge=1)
    itemSnapshot: dict
    selectedStoreId: Optional[str] = None


class CartItemUpdateIn(BaseModel):
    quantity: int = Field(..., ge=1)


# ---------------------------------------------------------
# MODULE VALIDATION
# ---------------------------------------------------------

def normalize_module(module: str) -> str:
    normalized = module.strip().upper()

    if normalized not in ("GROCERY", "RESTAURANT"):
        api_error(
            400,
            "INVALID_BUSINESS_MODULE",
            "module must be GROCERY or RESTAURANT.",
        )

    return normalized


# ---------------------------------------------------------
# GET OR CREATE CUSTOMER CART
# ---------------------------------------------------------

async def get_customer_cart(
    db: AsyncSession,
    customer_id: str,
    module: str,
    create: bool = False,
):
    result = await db.execute(
        select(Cart).where(
            Cart.customer_id == customer_id,
            Cart.business_module == module,
        )
    )

    cart = result.scalar_one_or_none()

    if cart is None and create:
        cart = Cart(
            customer_id=customer_id,
            business_module=module,
        )

        db.add(cart)
        await db.flush()

    return cart


# ---------------------------------------------------------
# BUILD CART RESPONSE
# Uses explicit async query - avoids lazy loading
# ---------------------------------------------------------

async def build_cart_response(
    db: AsyncSession,
    cart: Optional[Cart],
    module: str,
):
    if cart is None:
        return {
            "businessModule": module,
            "cartId": None,
            "selectedStoreId": None,
            "items": [],
            "itemCount": 0,
        }

    result = await db.execute(
        select(CartItem).where(
            CartItem.cart_id == cart.id
        )
    )

    cart_items = result.scalars().all()

    items = [
        {
            "itemId": item.item_id,
            "quantity": item.quantity,
            "itemSnapshot": item.item_snapshot,
        }
        for item in cart_items
    ]

    return {
        "businessModule": cart.business_module,
        "cartId": cart.id,
        "selectedStoreId": cart.selected_store_id,
        "items": items,
        "itemCount": sum(item["quantity"] for item in items),
    }


# ---------------------------------------------------------
# GET CUSTOMER CART
# GET /cart?module=GROCERY
# ---------------------------------------------------------

@router.get("")
async def get_cart(
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    module = normalize_module(module)

    cart = await get_customer_cart(
        db,
        customer.id,
        module,
    )

    return await build_cart_response(db, cart, module)


# ---------------------------------------------------------
# ADD ITEM TO CART
# POST /cart/items?module=GROCERY
# ---------------------------------------------------------

@router.post("/items")
async def add_cart_item(
    body: CartItemAddIn,
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    module = normalize_module(module)

    cart = await get_customer_cart(
        db,
        customer.id,
        module,
        create=True,
    )

    # If selected store changes, clear only this module's items.
    if body.selectedStoreId:
        if (
            cart.selected_store_id
            and cart.selected_store_id != body.selectedStoreId
        ):
            await db.execute(
                delete(CartItem).where(
                    CartItem.cart_id == cart.id
                )
            )

        cart.selected_store_id = body.selectedStoreId

    # Find existing item using an explicit async query.
    result = await db.execute(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.item_id == body.itemId,
        )
    )

    existing_item = result.scalar_one_or_none()

    if existing_item:
        existing_item.quantity += body.quantity
        existing_item.item_snapshot = body.itemSnapshot

    else:
        new_item = CartItem(
            cart_id=cart.id,
            item_id=body.itemId,
            quantity=body.quantity,
            item_snapshot=body.itemSnapshot,
        )

        db.add(new_item)

    await db.commit()

    return await build_cart_response(db, cart, module)


# ---------------------------------------------------------
# UPDATE CART ITEM QUANTITY
# PATCH /cart/items/{itemId}?module=GROCERY
# ---------------------------------------------------------

@router.patch("/items/{itemId}")
async def update_cart_item(
    itemId: str,
    body: CartItemUpdateIn,
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    module = normalize_module(module)

    cart = await get_customer_cart(
        db,
        customer.id,
        module,
    )

    if cart is None:
        api_error(404, "CART_NOT_FOUND", "Cart not found.")

    result = await db.execute(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.item_id == itemId,
        )
    )

    item = result.scalar_one_or_none()

    if item is None:
        api_error(
            404,
            "CART_ITEM_NOT_FOUND",
            "Cart item not found.",
        )

    item.quantity = body.quantity

    await db.commit()

    return await build_cart_response(db, cart, module)


# ---------------------------------------------------------
# REMOVE ONE CART ITEM
# DELETE /cart/items/{itemId}?module=GROCERY
# ---------------------------------------------------------

@router.delete("/items/{itemId}")
async def remove_cart_item(
    itemId: str,
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    module = normalize_module(module)

    cart = await get_customer_cart(
        db,
        customer.id,
        module,
    )

    if cart is None:
        api_error(404, "CART_NOT_FOUND", "Cart not found.")

    result = await db.execute(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.item_id == itemId,
        )
    )

    item = result.scalar_one_or_none()

    if item is None:
        api_error(
            404,
            "CART_ITEM_NOT_FOUND",
            "Cart item not found.",
        )

    await db.delete(item)
    await db.commit()

    return await build_cart_response(db, cart, module)


# ---------------------------------------------------------
# CLEAR CURRENT MODULE CART
# DELETE /cart?module=GROCERY
# ---------------------------------------------------------

@router.delete("")
async def clear_cart(
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):
    module = normalize_module(module)

    cart = await get_customer_cart(
        db,
        customer.id,
        module,
    )

    if cart is None:
        return await build_cart_response(db, None, module)

    await db.execute(
        delete(CartItem).where(
            CartItem.cart_id == cart.id
        )
    )

    cart.selected_store_id = None

    await db.commit()

    return await build_cart_response(db, cart, module)


# ---------------------------------------------------------
# EXISTING LOCATION CHANGE & BASKET COMPATIBILITY
# POST /cart/validate-location
# ---------------------------------------------------------

@router.post("/validate-location")
async def validate_location(
    body: ValidateLocationIn,
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    if not body.items:
        api_error(
            400,
            "EMPTY_BASKET",
            "items array must have at least 1 item.",
        )

    loc = body.location or {}

    if not any(
        k in loc and loc[k] is not None
        for k in ("addressId", "storeId", "postalCode", "lat")
    ):
        api_error(
            400,
            "MISSING_LOCATION",
            "Target location must include addressId, storeId, postalCode, or lat/lng.",
        )

    store = await resolve_store(
        db,
        store_id=loc.get("storeId"),
        postal_code=loc.get("postalCode"),
        lat=loc.get("lat"),
        lng=loc.get("lng"),
        address_id=loc.get("addressId"),
        customer=customer,
    )

    if not store:
        unavailable = [
            {
                "productId": item["productId"],
                "requestedQuantity": item["quantity"],
                "availableQuantity": 0,
                "reason": "AREA_UNSERVICEABLE",
                "message": "Delivery is not available in the selected area.",
            }
            for item in body.items
        ]

        return {
            "serviceable": False,
            "resolvedStore": None,
            "canCheckout": False,
            "compatibleItems": [],
            "unavailableItems": unavailable,
        }

    compatible = []
    unavailable = []

    for item in body.items:
        pid = item.get("productId")
        qty = item.get("quantity", 1)
        expected_price = item.get("expectedPrice")

        if not pid or not isinstance(qty, int) or qty < 1:
            api_error(
                422,
                "INVALID_QUANTITY",
                "Each item must have a valid productId and integer quantity >= 1.",
            )

        inv_res = await db.execute(
            select(Product, StoreInventory)
            .join(
                StoreInventory,
                StoreInventory.product_id == Product.id,
            )
            .where(
                StoreInventory.store_id == store.id,
                Product.id == pid,
                Product.is_active == True,
            )
        )

        row = inv_res.first()

        if not row:
            unavailable.append({
                "productId": pid,
                "requestedQuantity": qty,
                "availableQuantity": 0,
                "reason": "NOT_CARRIED_AT_STORE",
                "message": f"Not available at {store.name}",
            })
            continue

        prod, inv = row

        current_price = (
            inv.store_price
            if inv.store_price is not None
            else prod.selling_price
        )

        if inv.available_quantity == 0:
            unavailable.append({
                "productId": pid,
                "requestedQuantity": qty,
                "availableQuantity": 0,
                "reason": "OUT_OF_STOCK",
                "message": f"Out of stock at {store.name}",
            })

        elif inv.available_quantity < qty:
            unavailable.append({
                "productId": pid,
                "requestedQuantity": qty,
                "availableQuantity": inv.available_quantity,
                "reason": "INSUFFICIENT_STOCK",
                "message": f"Only {inv.available_quantity} left at {store.name}",
            })

        else:
            price_changed = (
                expected_price is not None
                and float(expected_price) != float(current_price)
            )

            compatible.append({
                "productId": pid,
                "requestedQuantity": qty,
                "availableQuantity": inv.available_quantity,
                "currentPrice": current_price,
                "priceChanged": price_changed,
            })

    return {
        "serviceable": True,
        "resolvedStore": {
            "id": store.id,
            "name": store.name,
            "deliveryEstimate": store.delivery_estimate,
        },
        "canCheckout": len(unavailable) == 0,
        "compatibleItems": compatible,
        "unavailableItems": unavailable,
    }
