"""Append-only audit logging (FR-14, AT-AUD-01).

Every alert read, document upload, feedback, notice ack writes one row here.
No UPDATE/DELETE paths exist for this table anywhere in the codebase.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from hr_assistant.platform.db.models import AuditLog


def audit(
    session: Session, actor_pid: str | None, action: str, object_type: str, object_id: str
) -> None:
    """Write one audit row inside the caller's transaction."""
    session.add(
        AuditLog(
            actor_pid=actor_pid,
            action=action,
            object_type=object_type,
            object_id=object_id,
        )
    )
