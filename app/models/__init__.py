"""Import all models here so they register on `Base.metadata`.

This module must be imported before Alembic autogeneration or before the
first use of any relationship that references another model by string name.
"""
from app.db.base import Base  # noqa: F401
from app.models.user import User, RefreshToken, UserRole  # noqa: F401
from app.models.project import Project, ProjectMember, ProjectMemberRole  # noqa: F401
from app.models.label import Label, task_labels  # noqa: F401
from app.models.task import Task, TaskStatus, TaskPriority  # noqa: F401
from app.models.comment import Comment  # noqa: F401
from app.models.activity import TaskActivity, TaskActivityType  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401

__all__ = [
    "Base",
    "User",
    "RefreshToken",
    "UserRole",
    "Project",
    "ProjectMember",
    "ProjectMemberRole",
    "Label",
    "task_labels",
    "Task",
    "TaskStatus",
    "TaskPriority",
    "Comment",
    "TaskActivity",
    "TaskActivityType",
    "AuditLog",
]
