
from sqlalchemy.orm import Session

from app.modules.admin.models.audit_event import AuditEvent


def record_admin_audit_event(
    db: Session,
    admin_user_id: int,
    admin_name: str,
    action: str,
    module: str,
    target_id: str | None,
    summary: str,
):
    """
    Add an administrative audit event to the current
    database transaction.

    Does not commit. The calling operation controls
    the transaction.
    """

    event = AuditEvent(
        admin_user_id=admin_user_id,
        admin_name=admin_name,
        action=action,
        module=module,
        target_id=target_id,
        summary=summary,
    )

    db.add(event)

    return event
