"""Task activity history model — an append-only audit trail per task."""
import enum
import uuid
from typing import Optional

from sqlalchemy import Enum as SAEnum, ForeignKey, JSON
from app.db.types import GUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, UUIDPrimaryKeyMixin
from sqlalchemy import DateTime, func
from datetime import datetime


class TaskActivityType(str, enum.Enum):
    CREATED = "created"
    STATUS_CHANGED = "status_changed"
    PRIORITY_CHANGED = "priority_changed"
    ASSIGNED = "assigned"
    UNASSIGNED = "unassigned"
    DUE_DATE_CHANGED = "due_date_changed"
    COMMENT_ADDED = "comment_added"
    LABEL_ADDED = "label_added"
    LABEL_REMOVED = "label_removed"
    UPDATED = "updated"


class TaskActivity(UUIDPrimaryKeyMixin, Base):
    """Immutable record of a single change made to a task."""

    __tablename__ = "task_activities"

    task_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    activity_type: Mapped[TaskActivityType] = mapped_column(
        SAEnum(TaskActivityType, name="task_activity_type"), nullable=False
    )
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    task: Mapped["Task"] = relationship(back_populates="activities")
    actor: Mapped[Optional["User"]] = relationship()
