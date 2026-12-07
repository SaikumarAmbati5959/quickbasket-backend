import csv
from io import StringIO
from math import ceil
from datetime import datetime
from decimal import Decimal
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.modules.admin.database import get_db
from app.modules.admin.core.dependencies import get_current_admin
from app.modules.admin.models.order import Order
from app.modules.admin.schemas.orders import (OrderListItem, OrderListResponse, OrderDetailResponseWrapper,
    OrderItemResponse, OrderTimelineItem, OrderTimelineResponse, OrderInterventionRequest,
    OrderStatusUpdateRequest, Pagination)

router = APIRouter(prefix="/orders", tags=["Orders"])

def _order_or_404(db: Session, order_id: str):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order

def _items(order: Order) -> list[dict[str, Any]]:
    value = order.items_snapshot or []
    if isinstance(value, dict):
        value = value.get("items", [])
    return value if isinstance(value, list) else []

def _timeline(order: Order) -> list[dict[str, Any]]:
    value = order.status_history or []
    if isinstance(value, dict):
        value = value.get("history", value.get("items", []))
    return value if isinstance(value, list) else []

@router.get("/statistics")
def get_order_statistics(db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    total = db.query(func.count(Order.id)).scalar() or 0
    revenue = db.query(func.coalesce(func.sum(Order.total), 0)).scalar() or 0
    rows = db.query(Order.status, func.count(Order.id)).group_by(Order.status).all()
    return {"message":"Order statistics retrieved successfully", "data":{"total_orders":total,"total_revenue":revenue,"status_counts":{s or "unknown":c for s,c in rows}}}

@router.get("/export")
def export_orders(status: str | None = None, db: Session = Depends(get_db), current_admin=Depends(get_current_admin)):
    q=db.query(Order)
    if status: q=q.filter(Order.status==status)
    rows=q.order_by(Order.created_at.desc()).all()
    output=StringIO(); w=csv.writer(output)
    w.writerow(["ID","Order Number","Customer ID","Store ID","Status","Created At","Subtotal","Delivery Fee","Discount","Total","Currency","Payment Method"])
    for o in rows: w.writerow([o.id,o.order_number,o.customer_id,o.store_id,o.status,o.created_at.isoformat() if o.created_at else "",o.subtotal,o.delivery_fee,o.discount,o.total,o.currency,o.payment_method])
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=quickbasket_orders.csv"})

@router.get("", response_model=OrderListResponse)
def get_orders(page:int=Query(1,ge=1), page_size:int=Query(20,ge=1,le=100), status:str|None=None,
    customer_id:str|None=None, store_id:str|None=None, search:str|None=None,
    date_from:datetime|None=None, date_to:datetime|None=None,
    db:Session=Depends(get_db), current_admin=Depends(get_current_admin)):
    q=db.query(Order)
    if status: q=q.filter(Order.status==status)
    if customer_id: q=q.filter(Order.customer_id==customer_id)
    if store_id: q=q.filter(Order.store_id==store_id)
    if search:
        term=f"%{search.strip()}%"
        q=q.filter(or_(Order.id.ilike(term),Order.order_number.ilike(term),Order.customer_id.ilike(term),Order.store_id.ilike(term)))
    if date_from: q=q.filter(Order.created_at>=date_from)
    if date_to: q=q.filter(Order.created_at<=date_to)
    total=q.count(); rows=q.order_by(Order.created_at.desc()).offset((page-1)*page_size).limit(page_size).all()
    items=[{"id":o.id,"orderNumber":o.order_number,"customerId":o.customer_id,"customerName":None,"customer":o.customer_id,"customerPhone":None,
        "store":o.store_id or "—","status":o.status,"total":float(o.total or 0),"amount":float(o.total or 0),
        "paymentStatus":None,"paymentMethod":o.payment_method,"createdAt":o.created_at.isoformat() if o.created_at else None,
        "placedAt":o.created_at.isoformat() if o.created_at else None} for o in rows]
    return OrderListResponse(message="Orders retrieved successfully",data=[OrderListItem.model_validate(o) for o in rows],items=items,
        pagination=Pagination(page=page,page_size=page_size,total_records=total,total_pages=ceil(total/page_size) if total else 0))

@router.get("/{order_id}", response_model=OrderDetailResponseWrapper)
def get_order_details(order_id:str,db:Session=Depends(get_db),current_admin=Depends(get_current_admin)):
    order=_order_or_404(db,order_id)
    return {"message":"Order details retrieved successfully","data":order}

@router.get("/{order_id}/items")
def get_order_items(order_id:str,db:Session=Depends(get_db),current_admin=Depends(get_current_admin)):
    order=_order_or_404(db,order_id)
    return {"message":"Order items retrieved successfully","data":_items(order)}

@router.get("/{order_id}/timeline",response_model=OrderTimelineResponse)
def get_order_timeline(order_id:str,db:Session=Depends(get_db),current_admin=Depends(get_current_admin)):
    order=_order_or_404(db,order_id)
    return OrderTimelineResponse(data=[OrderTimelineItem.model_validate(x) for x in _timeline(order)])

@router.patch("/{order_id}/status")
def update_order_status(order_id:str,payload:OrderStatusUpdateRequest,db:Session=Depends(get_db),current_admin=Depends(get_current_admin)):
    order=_order_or_404(db,order_id); previous=order.status
    if previous==payload.status: raise HTTPException(status_code=400,detail="Order already has this status")
    history=_timeline(order)
    history.append({"previous_status":previous,"new_status":payload.status,"status":payload.status,"changed_by":str(current_admin.user_id),"change_reason":payload.reason,"changed_at":datetime.now().astimezone().isoformat()})
    order.status=payload.status; order.status_history=history
    db.commit(); db.refresh(order)
    return {"message":"Order status updated successfully","data":{"id":order.id,"order_number":order.order_number,"previous_status":previous,"new_status":order.status,"updated_at":order.created_at}}

@router.post("/{order_id}/interventions",status_code=501)
def create_order_intervention(order_id:str,payload:OrderInterventionRequest,db:Session=Depends(get_db),current_admin=Depends(get_current_admin)):
    _order_or_404(db,order_id)
    raise HTTPException(status_code=501,detail="Order interventions require an intervention table compatible with VARCHAR order IDs. The current order schema does not define this storage.")
