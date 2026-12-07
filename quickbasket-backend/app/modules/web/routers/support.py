"""
Section 9 — General Customer Support Tickets
POST /api/customer/support/tickets
"""
import uuid
import random
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.web.database import get_db
from app.modules.web.models import SupportTicket
from app.modules.web.schemas import SupportTicketIn, SupportTicketOut
from app.modules.web.security import get_optional_customer

router = APIRouter(prefix="/api/customer/support", tags=["Support"])


@router.post("/tickets", response_model=SupportTicketOut, status_code=201)
async def create_support_ticket(
    body: SupportTicketIn,
    customer=Depends(get_optional_customer),
    db: AsyncSession = Depends(get_db),
):
    ticket_id = f"TICKET-{random.randint(1000, 9999)}"
    ticket = SupportTicket(
        id=ticket_id,
        ticket_number=ticket_id,
        customer_id=customer.id if customer else None,
        subject=body.subject.strip(),
        category=body.category,
        order_id=body.orderId,
        message=body.message.strip(),
        status="Open",
    )
    db.add(ticket)
    await db.commit()
    await db.refresh(ticket)

    return SupportTicketOut(
        ticket={
            "id": ticket.id,
            "ticketNumber": ticket.ticket_number,
            "subject": ticket.subject,
            "category": ticket.category,
            "orderId": ticket.order_id,
            "message": ticket.message,
            "status": ticket.status,
            "createdAt": ticket.created_at.isoformat(),
        }
    )

