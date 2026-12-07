
from math import ceil
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.modules.admin.database import get_db
from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.models.customer import Customer
from app.modules.admin.models.customer_address import CustomerAddress
from app.modules.admin.models.order import Order


router = APIRouter(prefix="/customers", tags=["Customers"])


class CustomerStatusUpdate(BaseModel):
    status: str
    reason: str | None = Field(default=None, max_length=500)


def get_customer_or_404(db: Session, customer_id: str):
    customer = (
        db.query(Customer)
        .filter(Customer.id == customer_id)
        .first()
    )

    if not customer:
        raise HTTPException(
            status_code=404,
            detail="Customer not found",
        )

    return customer


def address_to_dict(address: CustomerAddress):
    return {
        "id": address.id,
        "label": address.label,
        "recipient": address.recipient,
        "phone": address.phone,
        "line1": address.line1,
        "line2": address.line2,
        "landmark": address.landmark,
        "city": address.city,
        "state": address.state,
        "postal_code": address.postal_code,
        "lat": float(address.lat) if address.lat is not None else None,
        "lng": float(address.lng) if address.lng is not None else None,
        "place_id": address.place_id,
        "is_default": address.is_default,
    }


@router.get("")
def list_customers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    query = db.query(Customer)

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Customer.id.ilike(term),
                Customer.name.ilike(term),
                Customer.phone.ilike(term),
                Customer.email.ilike(term),
            )
        )

    if status:
        query = query.filter(Customer.status == status.upper())

    total = query.count()

    customers = (
        query.order_by(Customer.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    data = []

    for customer in customers:
        order_count = (
            db.query(func.count(Order.id))
            .filter(Order.customer_id == customer.id)
            .scalar()
            or 0
        )

        data.append({
            "id": customer.id,
            "name": customer.name,
            "phone": customer.phone,
            "email": customer.email,
            "status": customer.status,
            "created_at": customer.created_at,
            "total_orders": order_count,
        })

    return {
        "message": "Customers retrieved successfully",
        "data": data,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_records": total,
            "total_pages": ceil(total / page_size) if total else 0,
        },
    }


@router.get("/{customer_id}")
def get_customer_details(
    customer_id: str,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    customer = get_customer_or_404(db, customer_id)

    addresses = (
        db.query(CustomerAddress)
        .filter(CustomerAddress.customer_id == customer_id)
        .all()
    )

    order_count = (
        db.query(func.count(Order.id))
        .filter(Order.customer_id == customer_id)
        .scalar()
        or 0
    )

    total_spent = (
        db.query(func.coalesce(func.sum(Order.total), 0))
        .filter(
            Order.customer_id == customer_id,
            func.upper(Order.status) == "DELIVERED",
        )
        .scalar()
        or 0
    )

    return {
        "message": "Customer details retrieved successfully",
        "data": {
            "id": customer.id,
            "name": customer.name,
            "phone": customer.phone,
            "email": customer.email,
            "status": customer.status,
            "suspension_reason": customer.suspension_reason,
            "created_at": customer.created_at,
            "addresses": [
                address_to_dict(address)
                for address in addresses
            ],
            "order_summary": {
                "total_orders": order_count,
                "delivered_order_value": float(total_spent),
            },
        },
    }


@router.get("/{customer_id}/orders")
def get_customer_orders(
    customer_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    get_customer_or_404(db, customer_id)

    query = db.query(Order).filter(
        Order.customer_id == customer_id
    )

    if status:
        query = query.filter(Order.status == status)

    total = query.count()

    orders = (
        query.order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    data = [
        {
            "id": order.id,
            "order_number": order.order_number,
            "status": order.status,
            "total": float(order.total or 0),
            "currency": order.currency,
            "payment_method": order.payment_method,
            "created_at": order.created_at,
        }
        for order in orders
    ]

    return {
        "message": "Customer orders retrieved successfully",
        "data": data,
        "pagination": {
            "page": page,
            "page_size": page_size,
            "total_records": total,
            "total_pages": ceil(total / page_size) if total else 0,
        },
    }


@router.patch("/{customer_id}/status")
def update_customer_status(
    customer_id: str,
    payload: CustomerStatusUpdate,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    customer = get_customer_or_404(db, customer_id)

    new_status = payload.status.strip().upper()

    if new_status not in {"ACTIVE", "SUSPENDED"}:
        raise HTTPException(
            status_code=400,
            detail="Status must be ACTIVE or SUSPENDED",
        )

    reason = payload.reason.strip() if payload.reason else None

    if new_status == "SUSPENDED" and not reason:
        raise HTTPException(
            status_code=400,
            detail="A suspension reason is required",
        )

    if new_status == customer.status:
        raise HTTPException(
            status_code=400,
            detail=f"Customer is already {new_status}",
        )

    previous_status = customer.status

    customer.status = new_status
    customer.suspension_reason = (
        reason if new_status == "SUSPENDED" else None
    )

    try:
        db.commit()
        db.refresh(customer)
    except Exception:
        db.rollback()
        raise

    return {
        "message": "Customer status updated successfully",
        "data": {
            "id": customer.id,
            "previous_status": previous_status,
            "status": customer.status,
            "suspension_reason": customer.suspension_reason,
        },
    }
