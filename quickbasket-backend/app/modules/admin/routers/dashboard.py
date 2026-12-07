from datetime import date, datetime, time, timezone, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text, func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from app.modules.admin.models.audit_event import AuditEvent
from app.modules.admin.models.issue import Issue
from app.modules.admin.models.support_ticket import SupportTicket
from app.modules.admin.database import get_db
from app.modules.admin.models.customer import Customer
from app.modules.admin.models.merchant import Merchant
from app.modules.admin.models.product import Product
from app.modules.admin.models.order import Order
from fastapi import HTTPException
from decimal import Decimal
from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.schemas.dashboard import (
    DashboardResponse,
    DashboardStats,
    PlatformHealth,
)

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"],
)


# ---------------------------------------------------------
# Get Dashboard
# GET /dashboard
# ---------------------------------------------------------

@router.get("", response_model=None)
def get_dashboard(
    from_date: date | None = Query(default=None, alias="from"),
    to_date: date | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    """Return the consolidated dashboard contract consumed by admin-web."""
    today = datetime.now(timezone.utc).date()
    start_date = from_date or today.replace(day=1)
    end_date = to_date or today
    if start_date > end_date:
        raise HTTPException(status_code=400, detail="from cannot be after to")

    start_dt = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)

    selected_orders = (
        db.query(Order)
        .filter(Order.created_at >= start_dt, Order.created_at < end_dt)
        .order_by(Order.created_at.asc())
        .all()
    )
    # Dashboard KPI cards use all-time totals, matching the Orders Statistics API.
    all_orders_count = db.query(func.count(Order.id)).scalar() or 0
    revenue_total = (
        db.query(func.coalesce(func.sum(Order.total), 0)).scalar()
        or Decimal("0.00")
    )

    # Customer records use the shared customer-service schema (customers.id).
    total_customers = db.query(func.count(Customer.id)).scalar() or 0
    total_merchants = db.query(func.count(Merchant.merchant_id)).scalar() or 0
    active_merchants = db.query(func.count(Merchant.merchant_id)).filter(Merchant.status.ilike("approved")).scalar() or 0
    pending_merchants = db.query(func.count(Merchant.merchant_id)).filter(Merchant.status.ilike("pending")).scalar() or 0
    open_issues = db.query(func.count(Issue.issue_id)).filter(Issue.status.ilike("open")).scalar() or 0
    open_support = db.query(func.count(SupportTicket.ticket_id)).filter(SupportTicket.status.ilike("open")).scalar() or 0

    # Build one point per calendar day for the selected period.
    daily = {}
    cursor = start_date
    while cursor <= end_date:
        daily[cursor] = {"orders": 0, "revenue": Decimal("0.00")}
        cursor += timedelta(days=1)
    for order in selected_orders:
        order_day = order.created_at.date()
        if order_day in daily:
            daily[order_day]["orders"] += 1
            daily[order_day]["revenue"] += order.total or Decimal("0.00")

    # Windows-compatible day formatting.
    labels = [day.strftime("%b %d").replace(" 0", " ") for day in daily]
    order_points = [values["orders"] for values in daily.values()]
    revenue_points = [float(values["revenue"]) for values in daily.values()]

    # Status distribution is all-time, consistent with the KPI totals.
    status_rows = (
        db.query(Order.status, func.count(Order.id))
        .group_by(Order.status)
        .all()
    )
    palette = {
        "delivered": "#16a34a", "processing": "#f59e0b", "preparing": "#f59e0b",
        "out for delivery": "#3b82f6", "cancelled": "#ef4444", "refunded": "#94a3b8",
    }
    status_distribution = [
        {"label": (status or "Unknown").replace("_", " ").title(),
         "count": count,
         "percentage": round((count / all_orders_count) * 100, 1) if all_orders_count else 0,
         "color": palette.get((status or "").replace("_", " ").lower(), "#64748b")}
        for status, count in status_rows
    ]

    recent_order_records = (
        db.query(Order)
        .order_by(Order.created_at.desc())
        .limit(10)
        .all()
    )
    recent_orders = []
    for order in recent_order_records:
        address = order.delivery_address_snapshot if isinstance(order.delivery_address_snapshot, dict) else {}
        store_name = address.get("storeName") or address.get("store_name") or "—"
        recent_orders.append({
            "id": order.order_number,
            "store": store_name,
            "customer": order.customer_id,
            "amount": f"₹{float(order.total or 0):,.2f}",
            "total": float(order.total or 0),
            "status": (order.status or "unknown").replace("_", " ").title(),
            "time": order.created_at.strftime("%I:%M %p") if order.created_at else "—",
        })

    review_queue = []
    if pending_merchants:
        review_queue.append({"id": "merchant-applications", "label": "Merchant Applications", "count": pending_merchants})
    if open_issues:
        review_queue.append({"id": "issues-refunds", "label": "Open Issues", "count": open_issues})

    try:
        db.execute(text("SELECT 1"))
        database_status = "healthy"
    except SQLAlchemyError:
        db.rollback()
        database_status = "unhealthy"

    return {
        "stats": [
            {"label": "Total Orders", "value": f"{all_orders_count:,}", "change": "+0%", "color": "sage"},
            {"label": "Total Revenue", "value": f"₹{float(revenue_total):,.2f}", "change": "+0%", "color": "emerald"},
            {"label": "Registered customers", "value": f"{total_customers:,}", "change": "+0%", "color": "sand"},
            {"label": "Active Merchants", "value": f"{active_merchants:,}", "change": "+0%", "color": "blue"},
            {"label": "Active Riders", "value": "0", "change": "+0%", "color": "teal"},
        ],
        "orderVolume": {
            "total": f"{all_orders_count:,}",
            "change": "+0%",
            "months": order_points,
            "revenueTotal": f"₹{float(revenue_total):,.2f}",
            "revenueChange": "+0%",
            "revenuePoints": revenue_points,
            "labels": labels,
        },
        "orderStatusDistribution": status_distribution,
        "reviewQueue": review_queue,
        "recentOrders": recent_orders,
        "supportRequests": open_support,
        "supportDescription": "Open Support to review and resolve customer requests.",
        "platformHealth": {
            "label": "All services running smoothly" if database_status == "healthy" else "Database health needs attention",
            "description": f"API is responding; database status: {database_status}.",
        },
    }


# ---------------------------------------------------------
# Dashboard Overview
# GET /dashboard/overview
# ---------------------------------------------------------

@router.get("/overview")
def get_dashboard_overview(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    total_customers = db.query(Customer).count()

    total_merchants = db.query(Merchant).count()

    active_merchants = (
        db.query(Merchant)
        .filter(Merchant.status == "approved")
        .count()
    )

    pending_merchants = (
        db.query(Merchant)
        .filter(Merchant.status == "pending")
        .count()
    )

    total_products = db.query(Product).count()

    active_products = (
        db.query(Product)
        .filter(Product.is_active.is_(True))
        .count()
    )

    return {
        "message": "Dashboard overview retrieved successfully",
        "data": {
            "total_customers": total_customers,
            "total_merchants": total_merchants,
            "active_merchants": active_merchants,
            "pending_merchants": pending_merchants,
            "total_products": total_products,
            "active_products": active_products,
        },
    }


# ---------------------------------------------------------
# Order Statistics
# GET /dashboard/order-statistics
# ---------------------------------------------------------

@router.get("/order-statistics")
def get_order_statistics(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    status_results = (
        db.query(
            Order.status,
            func.count(Order.id).label("order_count"),
        )
        .group_by(Order.status)
        .order_by(Order.status)
        .all()
    )

    total_orders = sum(
        result.order_count for result in status_results
    )

    order_counts = [
        {
            "status": result.status,
            "count": result.order_count,
        }
        for result in status_results
    ]

    return {
        "message": "Order statistics retrieved successfully",
        "data": {
            "total_orders": total_orders,
            "order_counts_by_status": order_counts,
        },
    }


# ---------------------------------------------------------
# Revenue Statistics
# GET /dashboard/revenue-statistics
# ---------------------------------------------------------

@router.get("/revenue-statistics")
def get_revenue_statistics(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    now = datetime.now(timezone.utc)

    today_start = datetime.combine(
        now.date(),
        time.min,
        tzinfo=timezone.utc,
    )

    tomorrow_start = datetime.combine(
        now.date() + timedelta(days=1),
        time.min,
        tzinfo=timezone.utc,
    )

    month_start = datetime(
        now.year,
        now.month,
        1,
        tzinfo=timezone.utc,
    )


    total_revenue = (
        db.query(func.coalesce(func.sum(Order.total), 0))
                .scalar()
    )

    today_revenue = (
        db.query(func.coalesce(func.sum(Order.total), 0))
        .filter(
            Order.created_at >= today_start,
            Order.created_at < tomorrow_start,
        )
        .scalar()
    )

    monthly_revenue = (
        db.query(func.coalesce(func.sum(Order.total), 0))
        .filter(
            Order.created_at >= month_start,
        )
        .scalar()
    )

    # The current orders schema has no payment_status column.
    paid_orders = None

    return {
        "message": "Revenue statistics retrieved successfully",
        "data": {
            "total_revenue": total_revenue,
            "today_revenue": today_revenue,
            "monthly_revenue": monthly_revenue,
            "paid_orders": paid_orders,
            "currency": "INR",
        },
    }


# ---------------------------------------------------------
# Recent Orders
# GET /dashboard/recent-orders
# ---------------------------------------------------------

@router.get("/recent-orders")
def get_recent_orders(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    recent_orders = (
        db.query(Order)
        .order_by(Order.created_at.desc())
        .limit(limit)
        .all()
    )

    orders = [
        {
            "order_id": order.id,
            "order_number": order.order_number,
            "customer_id": order.customer_id,
            "customer_name": order.customer_id,
            "total_amount": order.total,
            "status": order.status,
            "payment_status": None,
            "placed_at": order.created_at,
        }
        for order in recent_orders
    ]

    return {
        "message": "Recent orders retrieved successfully",
        "data": {
            "total_records": len(orders),
            "orders": orders,
        },
    }

# ---------------------------------------------------------
# Recent Activities
# GET /dashboard/recent-activities
# ---------------------------------------------------------

@router.get("/recent-activities")
def get_recent_activities(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    recent_activities = (
        db.query(AuditEvent)
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
        .all()
    )

    activities = [
        {
            "id": activity.id,
            "admin_user_id": activity.admin_user_id,
            "admin_name": activity.admin_name,
            "action": activity.action,
            "module": activity.module,
            "target_id": activity.target_id,
            "summary": activity.summary,
            "ip_address": activity.ip_address,
            "created_at": activity.created_at,
        }
        for activity in recent_activities
    ]

    return {
        "message": "Recent activities retrieved successfully",
        "data": {
            "total_records": len(activities),
            "activities": activities,
        },
    }

# ---------------------------------------------------------
# Sales Trends
# GET /dashboard/sales-trends
# ---------------------------------------------------------

@router.get("/sales-trends")
def get_sales_trends(
    start_date: date,
    end_date: date,
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    if start_date > end_date:
        raise HTTPException(
            status_code=400,
            detail="start_date cannot be after end_date",
        )

    start_datetime = datetime.combine(
        start_date,
        time.min,
        tzinfo=timezone.utc,
    )

    end_datetime = datetime.combine(
        end_date + timedelta(days=1),
        time.min,
        tzinfo=timezone.utc,
    )

    results = (
        db.query(
            func.date(Order.created_at).label("sales_date"),
            func.count(Order.id).label("total_orders"),
            func.coalesce(
                func.sum(Order.total),
                0,
            ).label("revenue"),
        )
        .filter(
            Order.created_at >= start_datetime,
            Order.created_at < end_datetime,
        )
        .group_by(func.date(Order.created_at))
        .order_by(func.date(Order.created_at))
        .all()
    )

    sales_data = [
        {
            "date": str(result.sales_date),
            "total_orders": result.total_orders,
            "revenue": result.revenue,
        }
        for result in results
    ]

    total_orders = sum(
        item["total_orders"] for item in sales_data
    )

    total_revenue = sum(
        (item["revenue"] for item in sales_data),
        Decimal("0.00"),
    )

    return {
        "message": "Sales trends retrieved successfully",
        "data": {
            "start_date": str(start_date),
            "end_date": str(end_date),
            "total_orders": total_orders,
            "total_revenue": total_revenue,
            "sales": sales_data,
        },
    }

# ---------------------------------------------------------
# Platform Statistics
# GET /dashboard/platform-statistics
# ---------------------------------------------------------

@router.get("/platform-statistics")
def get_platform_statistics(
    db: Session = Depends(get_db),
    current_admin=Depends(get_current_admin),
):
    # Customer statistics
    total_customers = (
        db.query(func.count(Customer.id)).scalar() or 0
    )

    # Merchant statistics
    total_merchants = (
        db.query(func.count(Merchant.merchant_id)).scalar() or 0
    )

    active_merchants = (
        db.query(func.count(Merchant.merchant_id))
        .filter(Merchant.status == "approved")
        .scalar() or 0
    )

    pending_merchants = (
        db.query(func.count(Merchant.merchant_id))
        .filter(Merchant.status == "pending")
        .scalar() or 0
    )

    # Product statistics
    total_products = (
        db.query(func.count(Product.product_id)).scalar() or 0
    )

    active_products = (
        db.query(func.count(Product.product_id))
        .filter(Product.is_active.is_(True))
        .scalar() or 0
    )

    # Order statistics
    total_orders = (
        db.query(func.count(Order.id)).scalar() or 0
    )

    # Payment status is not stored in the current orders schema.
    paid_orders = None

    return {
        "message": "Platform statistics retrieved successfully",
        "data": {
            "customers": {
                "total": total_customers,
            },
            "merchants": {
                "total": total_merchants,
                "active": active_merchants,
                "pending": pending_merchants,
            },
            "products": {
                "total": total_products,
                "active": active_products,
            },
            "orders": {
                "total": total_orders,
                "paid": paid_orders,
            },
        },
    }
