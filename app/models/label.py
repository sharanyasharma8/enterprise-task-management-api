"""Label model and the task<->label association table."""
import uuid
from typing import List

from sqlalchemy import Column, ForeignKey, String, Table, UniqueConstraint
from app.db.types import GUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

task_labels = Table(
    "task_labels",
    Base.metadata,
    Column("task_id", GUID(), ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("label_id", GUID(), ForeignKey("labels.id", ondelete="CASCADE"), primary_key=True),
)


class Label(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "labels"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_labels_project_name"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#6B7280")

    tasks: Mapped[List["Task"]] = relationship(secondary=task_labels, back_populates="labels")
