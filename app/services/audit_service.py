"""Audit log recording service."""
import uuid
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx_var
from app.models.audit import AuditLog


class AuditService:
    def __init__(self, session: AsyncSession):
        self.session = session

    def record(
        self,
        *,
        actor_id: Optional[uuid.UUID],
        action: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
        request_id: Optional[str] = None,
    ) -> AuditLog:
        # Service callers do not need to thread request context through every
        # layer. Explicit IDs still take precedence for non-request workflows.
        if request_id is None:
            request_id = request_id_ctx_var.get()

        entry = AuditLog(
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_=metadata or {},
            request_id=request_id,
        )
        self.session.add(entry)
        return entry
