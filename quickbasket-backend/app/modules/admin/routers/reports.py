"""Read-only reporting endpoints backed by Admin-owned order and issue data."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.database import get_db
from app.modules.admin.models.order import Order
from app.modules.admin.models.issue import Issue
from app.modules.admin.models.issue_decision import IssueDecision

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])
SUPPORTED = {"sales", "orders", "refunds"}


def _period(range_id: str):
    now = datetime.now(timezone.utc)
    if range_id == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        bucket = "hour"
    elif range_id == "7d":
        start = now - timedelta(days=6)
        bucket = "day"
    elif range_id == "30d":
        start = now - timedelta(days=29)
        bucket = "day"
    elif range_id == "12m":
        start = now - timedelta(days=364)
        bucket = "month"
    else:
        raise HTTPException(status_code=422, detail="rangeId must be today, 7d, 30d, or 12m")
    return now, start, bucket


@router.get("/{report_type}")
def get_report(report_type: str, rangeId: str = Query("30d"), db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    if report_type not in SUPPORTED:
        raise HTTPException(status_code=501, detail=(
            f"The {report_type} report requires the external service integration. "
            "Customer, Merchant and Rider metrics are not stored in the Admin database."
        ))
    now, start, bucket = _period(rangeId)
    rows = db.query(Order).filter(Order.created_at >= start, Order.created_at <= now).order_by(Order.created_at.asc()).all()
    groups = defaultdict(lambda: {"orders": 0, "revenue": Decimal("0.00")})
    for order in rows:
        dt = order.created_at
        if bucket == "hour":
            key = dt.strftime("%H:00")
        elif bucket == "month":
            key = dt.strftime("%b %Y")
        else:
            key = dt.strftime("%d %b")
        groups[key]["orders"] += 1
        groups[key]["revenue"] += Decimal(str(order.total or 0))
    labels = list(groups.keys())
    order_values = [groups[k]["orders"] for k in labels]
    revenue_values = [float(groups[k]["revenue"]) for k in labels]
    total_orders = len(rows)
    total_revenue = sum((Decimal(str(v)) for v in revenue_values), Decimal("0.00"))
    avg_value = total_revenue / total_orders if total_orders else Decimal("0.00")

    status_counts = defaultdict(int)
    for order in rows:
        status_counts[str(order.status or "unknown").lower()] += 1
    distribution = [{"label": status.replace("_", " ").title(), "count": count,
                     "percentage": round(count * 100 / total_orders, 1) if total_orders else 0}
                    for status, count in sorted(status_counts.items())]

    if report_type == "sales":
        approved_decisions = db.query(IssueDecision).filter(
            IssueDecision.decision_by.in_(["admin", "admin_override"]),
            func.upper(IssueDecision.decision) == "APPROVED",
            IssueDecision.created_at >= start,
            IssueDecision.created_at <= now,
        ).all()
        refund_value = sum((Decimal(str(d.amount or 0)) for d in approved_decisions), Decimal("0.00"))
        return {"title": "Sales Report", "metricMode": "currency",
                "kpis": [{"label": "Total Revenue", "value": f"₹{total_revenue:,.2f}", "change": "Selected period", "tone": "emerald"},
                         {"label": "Total Orders", "value": str(total_orders), "change": "Selected period", "tone": "sage"},
                         {"label": "Avg. Order Value", "value": f"₹{avg_value:,.2f}", "change": "Paid revenue / orders", "tone": "blue"},
                         {"label": "Approved Refund Decisions", "value": f"₹{refund_value:,.2f}", "change": "Administrative approvals; not settlement", "tone": "rose"}],
                "trendTitle": "Revenue & Order Volume Trend", "trendSubtitle": "Paid order revenue compared with orders placed",
                "trendLabels": labels, "trendValues": revenue_values, "primarySeriesLabel": "Revenue (₹)",
                "secondarySeries": {"label": "Orders", "metricMode": "count", "values": order_values},
                "distributionTitle": "Order Status", "distributionTotalLabel": "Orders", "distributionTotalValue": str(total_orders),
                "distribution": distribution, "tableTitle": "Daily Sales Summary",
                "tableHeaders": ["Period", "Orders", "Paid Revenue (INR)"],
                "tableRows": [[label, groups[label]["orders"], f"₹{groups[label]['revenue']:,.2f}"] for label in labels]}

    if report_type == "orders":
        delivered = status_counts.get("delivered", 0)
        processing = sum(status_counts.get(s, 0) for s in ("processing", "confirmed", "shipped"))
        cancelled = status_counts.get("cancelled", 0)
        return {"title": "Orders Report", "metricMode": "count",
                "kpis": [{"label": "Total Orders", "value": str(total_orders), "change": "Selected period", "tone": "sage"},
                         {"label": "Delivered", "value": str(delivered), "change": "Recorded status", "tone": "emerald"},
                         {"label": "Processing", "value": str(processing), "change": "Confirmed / processing / shipped", "tone": "sand"},
                         {"label": "Cancelled", "value": str(cancelled), "change": "Recorded status", "tone": "rose"}],
                "trendTitle": "Orders Placed", "trendSubtitle": "Orders created in the selected period",
                "trendLabels": labels, "trendValues": order_values, "primarySeriesLabel": "Orders Placed",
                "distributionTitle": "Order Status Breakdown", "distributionTotalLabel": "Orders", "distributionTotalValue": str(total_orders),
                "distribution": distribution, "tableTitle": "Order Activity",
                "tableHeaders": ["Period", "Orders", "Paid Revenue (INR)"],
                "tableRows": [[label, groups[label]["orders"], f"₹{groups[label]['revenue']:,.2f}"] for label in labels]}

    issue_count = db.query(func.count(Issue.issue_id)).filter(Issue.created_at >= start, Issue.created_at <= now).scalar() or 0
    decisions = db.query(IssueDecision).filter(IssueDecision.created_at >= start, IssueDecision.created_at <= now,
                                               IssueDecision.decision_by.in_(["admin", "admin_override"])).all()
    approved = [d for d in decisions if str(d.decision).upper() == "APPROVED"]
    rejected = [d for d in decisions if str(d.decision).upper() == "REJECTED"]
    total_approved = sum((Decimal(str(d.amount or 0)) for d in approved), Decimal("0.00"))
    return {"title": "Refund Report", "metricMode": "currency",
            "kpis": [{"label": "Issue Cases", "value": str(issue_count), "change": "Cases opened in period", "tone": "sage"},
                     {"label": "Approved Decisions", "value": str(len(approved)), "change": "Admin decisions", "tone": "emerald"},
                     {"label": "Rejected Decisions", "value": str(len(rejected)), "change": "Admin decisions", "tone": "rose"},
                     {"label": "Approved Amount", "value": f"₹{total_approved:,.2f}", "change": "Not a payment settlement total", "tone": "blue"}],
            "trendTitle": "Refund Decision Activity", "trendSubtitle": "Administrative decision amounts are not payment settlements",
            "trendLabels": ["Approved", "Rejected"], "trendValues": [float(total_approved), len(rejected)],
            "primarySeriesLabel": "Approved amount / rejected count", "distributionTitle": "Decision Breakdown",
            "distributionTotalLabel": "Decisions", "distributionTotalValue": str(len(decisions)),
            "distribution": [{"label": "Approved", "count": len(approved), "percentage": round(len(approved)*100/len(decisions),1) if decisions else 0},
                            {"label": "Rejected", "count": len(rejected), "percentage": round(len(rejected)*100/len(decisions),1) if decisions else 0}],
            "tableTitle": "Refund Decisions", "tableHeaders": ["Decision ID", "Issue ID", "Decision", "Amount (INR)", "Created At"],
            "tableRows": [[d.decision_id, d.issue_id, d.decision, str(d.amount or 0), d.created_at.isoformat()] for d in decisions]}
