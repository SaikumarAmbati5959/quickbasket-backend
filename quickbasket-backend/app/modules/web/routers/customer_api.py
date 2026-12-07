
import os
import uuid

from datetime import datetime, timezone, timedelta
from typing import Optional, List

from fastapi import (
    APIRouter,
    Depends,
    Header,
    Query,
    File,
    Form,
    UploadFile,
    HTTPException,
)

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.web.database import get_db
from app.modules.web.models import Order, Issue, Product, StoreInventory
from app.modules.web.security import get_current_customer, api_error


router = APIRouter(
    prefix="/api/customer",
    tags=["Customer Issues & Reorder"],
)


ALLOWED_ISSUE_REASONS = {
    "MISSING_ITEM",
    "WRONG_ITEM",
    "DAMAGED_ITEM",
    "SPOILED_OR_EXPIRED",
    "QUALITY_ISSUE",
    "QUANTITY_MISMATCH",
    "DELIVERY_ISSUE",
    "OTHER",
}

ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}

UPLOAD_DIR = "uploads/issues"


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
# IMAGE VALIDATION
# ---------------------------------------------------------

def _is_valid_image_magic(data: bytes) -> bool:

    if data.startswith(b"\xff\xd8\xff"):
        return True

    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True

    if (
        len(data) >= 12
        and data[:4] == b"RIFF"
        and data[8:12] == b"WEBP"
    ):
        return True

    return False


# ---------------------------------------------------------
# ISSUE SERIALIZATION
# ---------------------------------------------------------

def serialize_issue(
    issue: Issue,
    detailed: bool = False,
) -> dict:

    data = {
        "id": issue.id,
        "orderId": issue.order_id,
        "reason": issue.reason,
        "description": issue.description,
        "status": issue.status,
        "createdAt": issue.created_at.isoformat(),
        "attachments": issue.attachments or [],
    }

    if detailed:
        data["resolution"] = issue.resolution
        data["refundAmount"] = issue.refund_amount
        data["history"] = issue.history or []

    return data


# ---------------------------------------------------------
# 6.1 CREATE ORDER ISSUE
# POST /api/customer/orders/{orderId}/issues
# ---------------------------------------------------------

ISSUE_REQUEST_OPENAPI = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["reason"],
                    "properties": {
                        "reason": {
                            "type": "string",
                            "description": (
                                "MISSING_ITEM, WRONG_ITEM, DAMAGED_ITEM, "
                                "SPOILED_OR_EXPIRED, QUALITY_ISSUE, "
                                "QUANTITY_MISMATCH, DELIVERY_ISSUE, OTHER"
                            ),
                        },
                        "description": {
                            "type": "string",
                            "nullable": True,
                        },
                        "itemIds": {
                            "type": "array",
                            "items": {
                                "type": "string",
                            },
                            "nullable": True,
                        },
                        "photos": {
                            "type": "array",
                            "description": (
                                "Upload up to 5 JPG, PNG or WebP images. "
                                "Optional."
                            ),
                            "items": {
                                "type": "string",
                                "format": "binary",
                            },
                            "nullable": True,
                        },
                    },
                },
            },
        },
    },
}


@router.post(
    "/orders/{orderId}/issues",
    status_code=201,
    openapi_extra=ISSUE_REQUEST_OPENAPI,
)
async def create_order_issue(
    orderId: str,
    reason: str = Form(...),
    description: Optional[str] = Form(None),
    itemIds: Optional[List[str]] = Form(None),
    photos: Optional[List[UploadFile]] = File(
        default=None,
        description="Optional: upload up to 5 JPG, PNG or WebP images.",
    ),
    idempotency_key: Optional[str] = Header(
        None,
        alias="Idempotency-Key",
    ),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    if not idempotency_key:
        api_error(
            400,
            "MISSING_IDEMPOTENCY_KEY",
            "Idempotency-Key header is mandatory for issue creation.",
        )

    if reason not in ALLOWED_ISSUE_REASONS:
        api_error(
            400,
            "INVALID_REASON",
            f"reason must be one of {sorted(ALLOWED_ISSUE_REASONS)}",
        )

    if description and len(description) > 500:
        api_error(
            400,
            "DESCRIPTION_TOO_LONG",
            "description must be up to 500 characters.",
        )

    scoped_idem_key = f"{customer.id}:{idempotency_key}"

    existing_res = await db.execute(
        select(Issue).where(
            Issue.idempotency_key == scoped_idem_key
        )
    )

    existing = existing_res.scalar_one_or_none()

    if existing:
        return {
            "success": True,
            "issue": serialize_issue(existing),
        }

    ord_res = await db.execute(
        select(Order).where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
    )

    order = ord_res.scalar_one_or_none()

    if not order:
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    attachment_urls = []

    if photos:

        if len(photos) > 5:
            api_error(
                400,
                "TOO_MANY_FILES",
                "Maximum 5 photos allowed.",
            )

        os.makedirs(
            UPLOAD_DIR,
            exist_ok=True,
        )

        for photo in photos:

            if photo.content_type not in ALLOWED_IMAGE_TYPES:
                api_error(
                    400,
                    "INVALID_FILE_TYPE",
                    "Only JPG, PNG, or WebP allowed.",
                )

            content = await photo.read()

            if len(content) > 10 * 1024 * 1024:
                api_error(
                    400,
                    "FILE_TOO_LARGE",
                    "Max 10 MB per file.",
                )

            if not _is_valid_image_magic(content):
                api_error(
                    400,
                    "INVALID_FILE_CONTENT",
                    "File content is not a valid JPG, PNG or WebP image.",
                )

            ext = (
                photo.filename.split(".")[-1].lower()
                if photo.filename and "." in photo.filename
                else "jpg"
            )

            if ext not in ("jpg", "jpeg", "png", "webp"):
                ext = "jpg"

            fname = f"{uuid.uuid4().hex}.{ext}"

            fpath = os.path.join(
                UPLOAD_DIR,
                fname,
            )

            with open(fpath, "wb") as f:
                f.write(content)

            attachment_urls.append(
                f"/uploads/issues/{fname}"
            )

    now_iso = datetime.now(timezone.utc).isoformat()

    issue_id = f"ISSUE-{uuid.uuid4().hex[:6].upper()}"

    issue = Issue(
        id=issue_id,
        order_id=orderId,
        customer_id=customer.id,
        reason=reason,
        description=description,
        item_ids=itemIds or [],
        attachments=attachment_urls,
        status="REQUESTED",
        history=[
            {
                "status": "REQUESTED",
                "at": now_iso,
                "note": "Issue reported by customer.",
            }
        ],
        idempotency_key=scoped_idem_key,
    )

    db.add(issue)

    await db.commit()
    await db.refresh(issue)

    return {
        "success": True,
        "issue": serialize_issue(issue),
    }


# ---------------------------------------------------------
# 6.2 LIST ORDER ISSUES
# GET /api/customer/orders/{orderId}/issues
# ---------------------------------------------------------

@router.get("/orders/{orderId}/issues")
async def list_order_issues(
    orderId: str,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    ord_res = await db.execute(
        select(Order).where(
            Order.id == orderId,
            Order.customer_id == customer.id,
        )
    )

    if not ord_res.scalar_one_or_none():
        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    res = await db.execute(
        select(Issue).where(
            Issue.order_id == orderId
        )
    )

    issues = res.scalars().all()

    return {
        "success": True,
        "issues": [
            serialize_issue(i)
            for i in issues
        ],
    }


# ---------------------------------------------------------
# 6.3 GET ISSUE DETAIL
# GET /api/customer/issues/{issueId}
# ---------------------------------------------------------

@router.get("/issues/{issueId}")
async def get_issue_detail(
    issueId: str,
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    res = await db.execute(
        select(Issue).where(
            Issue.id == issueId,
            Issue.customer_id == customer.id,
        )
    )

    issue = res.scalar_one_or_none()

    if not issue:
        api_error(
            404,
            "ISSUE_NOT_FOUND",
            "Issue not found.",
        )

    return {
        "success": True,
        "issue": serialize_issue(
            issue,
            detailed=True,
        ),
    }


# ---------------------------------------------------------
# 7.1 ORDER AGAIN
#
# GET /api/customer/orders/order-again?module=GROCERY
# GET /api/customer/orders/order-again?module=RESTAURANT
# ---------------------------------------------------------

@router.get("/orders/order-again")
async def order_again(
    limit: int = Query(12, ge=1, le=50),
    days: int = Query(90, ge=1, le=365),
    storeId: Optional[str] = Query(None),
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    module = normalize_module(module)

    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(days=days)
    )

    # IMPORTANT:
    # Fetch orders only from the requested business module.
    res = await db.execute(
        select(Order)
        .where(
            Order.customer_id == customer.id,
            Order.business_module == module,
            Order.created_at >= cutoff,
        )
        .order_by(Order.created_at.desc())
    )

    orders = res.scalars().all()

    freq = {}

    for order in orders:

        for item in (order.items_snapshot or []):

            # Support common snapshot identifier names.
            pid = (
                item.get("productId")
                or item.get("itemId")
                or item.get("id")
            )

            if not pid:
                continue

            if pid not in freq:
                freq[pid] = {
                    "count": 0,
                    "lastOrderedAt": order.created_at.isoformat(),
                    "snapshot": item,
                }

            freq[pid]["count"] += 1

    # -----------------------------------------------------
    # RESTAURANT ORDER HISTORY
    # -----------------------------------------------------
    # Restaurant catalog/inventory models are not yet
    # available in this router. Return historical snapshots
    # without querying Grocery Product or StoreInventory.
    # -----------------------------------------------------

    if module == "RESTAURANT":

        results = []

        for item_id, info in sorted(
            freq.items(),
            key=lambda kv: kv[1]["count"],
            reverse=True,
        )[:limit]:

            snapshot = info["snapshot"]

            results.append({
                "itemId": item_id,
                "name": (
                    snapshot.get("name")
                    or snapshot.get("itemName")
                    or "Restaurant item"
                ),
                "price": snapshot.get(
                    "sellingPrice",
                    snapshot.get("price"),
                ),
                "quantity": snapshot.get("quantity", 1),
                "totalTimesOrdered": info["count"],
                "lastOrderedAt": info["lastOrderedAt"],
                "availabilityChecked": False,
                "availabilityMessage": (
                    "Restaurant catalog availability is not configured yet."
                ),
            })

        return {
            "businessModule": module,
            "items": results,
        }

    # -----------------------------------------------------
    # GROCERY ORDER AGAIN
    # -----------------------------------------------------

    results = []

    for pid, info in sorted(
        freq.items(),
        key=lambda kv: kv[1]["count"],
        reverse=True,
    )[:limit]:

        p_res = await db.execute(
            select(Product).where(
                Product.id == pid,
                Product.is_active == True,
            )
        )

        prod = p_res.scalar_one_or_none()

        if not prod:
            continue

        avail_qty = 0
        price = prod.selling_price

        if storeId:

            inv_res = await db.execute(
                select(StoreInventory).where(
                    StoreInventory.store_id == storeId,
                    StoreInventory.product_id == pid,
                )
            )

            inv = inv_res.scalar_one_or_none()

            if inv:
                avail_qty = inv.available_quantity

                if inv.store_price is not None:
                    price = inv.store_price

        else:

            inv_res = await db.execute(
                select(StoreInventory).where(
                    StoreInventory.product_id == pid
                )
            )

            invs = inv_res.scalars().all()

            avail_qty = max(
                (i.available_quantity for i in invs),
                default=0,
            )

        results.append({
            "productId": prod.id,
            "name": prod.name,
            "sellingPrice": price,
            "mrp": prod.mrp,
            "unit": prod.unit,
            "availableQuantity": avail_qty,
            "inStock": avail_qty > 0,
            "totalTimesOrdered": info["count"],
            "lastOrderedAt": info["lastOrderedAt"],
        })

    return {
        "businessModule": module,
        "items": results,
    }


# ---------------------------------------------------------
# 7.2 REORDER PAST ORDER
#
# POST /api/customer/orders/{orderId}/reorder?module=GROCERY
# ---------------------------------------------------------

@router.post("/orders/{orderId}/reorder")
async def reorder_past_order(
    orderId: str,
    module: str = Query("GROCERY"),
    customer=Depends(get_current_customer),
    db: AsyncSession = Depends(get_db),
):

    module = normalize_module(module)

    res = await db.execute(
        select(Order).where(
            Order.id == orderId,
            Order.customer_id == customer.id,
            Order.business_module == module,
        )
    )

    order = res.scalar_one_or_none()

    if not order:

        # Distinguish a missing order from a wrong module.
        other_res = await db.execute(
            select(Order).where(
                Order.id == orderId,
                Order.customer_id == customer.id,
            )
        )

        other_order = other_res.scalar_one_or_none()

        if other_order:
            api_error(
                400,
                "BUSINESS_MODULE_MISMATCH",
                (
                    f"This order belongs to "
                    f"{other_order.business_module}, not {module}."
                ),
            )

        api_error(
            404,
            "ORDER_NOT_FOUND",
            "Order not found.",
        )

    # Restaurant reorder requires Restaurant catalog and
    # inventory validation. Never check Restaurant items
    # against Grocery Product/StoreInventory tables.
    if module == "RESTAURANT":
        api_error(
            501,
            "RESTAURANT_REORDER_NOT_CONFIGURED",
            (
                "Restaurant reorder availability requires "
                "Restaurant catalog and inventory integration."
            ),
        )

    available_items = []
    unavailable_items = []

    for item in (order.items_snapshot or []):

        pid = (
            item.get("productId")
            or item.get("itemId")
            or item.get("id")
        )

        qty = item.get("quantity", 1)

        p_res = await db.execute(
            select(Product).where(
                Product.id == pid,
                Product.is_active == True,
            )
        )

        prod = p_res.scalar_one_or_none()

        inv_res = await db.execute(
            select(StoreInventory).where(
                StoreInventory.store_id == order.store_id,
                StoreInventory.product_id == pid,
            )
        )

        inv = inv_res.scalar_one_or_none()

        if prod and inv and inv.available_quantity > 0:

            price = (
                inv.store_price
                if inv.store_price is not None
                else prod.selling_price
            )

            available_items.append({
                "productId": prod.id,
                "name": prod.name,
                "price": price,
                "quantity": min(
                    qty,
                    inv.available_quantity,
                ),
                "availableQuantity": inv.available_quantity,
            })

        else:

            unavailable_items.append({
                "productId": pid,
                "name": item.get("name", "Unknown Item"),
                "reason": "OUT_OF_STOCK",
            })

    return {
        "businessModule": module,
        "availableItems": available_items,
        "unavailableItems": unavailable_items,
    }
