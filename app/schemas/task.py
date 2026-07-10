"""Task request/response schemas."""
import uuid
from datetime import datetime
from typing import ClassVar, List, Optional

from pydantic import Field

from app.models.activity import TaskActivityType
from app.models.task import TaskPriority, TaskStatus
from app.schemas.common import ORMModel, PageParams
from app.schemas.label import LabelRead
from app.schemas.user import UserRead


class TaskCreate(ORMModel):
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=10_000)
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.TODO
    assignee_id: Optional[uuid.UUID] = None
    due_date: Optional[datetime] = None
    label_ids: List[uuid.UUID] = Field(default_factory=list)


class TaskUpdate(ORMModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=10_000)
    priority: Optional[TaskPriority] = None
    status: Optional[TaskStatus] = None
    assignee_id: Optional[uuid.UUID] = None
    due_date: Optional[datetime] = None
    label_ids: Optional[List[uuid.UUID]] = None


class TaskRead(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    assignee: Optional[UserRead] = None
    created_by: UserRead
    due_date: Optional[datetime] = None
    labels: List[LabelRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class TaskActivityRead(ORMModel):
    id: uuid.UUID
    activity_type: TaskActivityType
    actor: Optional[UserRead] = None
    payload: dict
    created_at: datetime


class TaskFilterParams(PageParams):
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    assignee_id: Optional[uuid.UUID] = None
    label_id: Optional[uuid.UUID] = None
    search: Optional[str] = Field(default=None, max_length=255)
    sort_by: str = Field(default="created_at")
    sort_order: str = Field(default="desc", pattern=r"^(asc|desc)$")

    ALLOWED_SORT_FIELDS: ClassVar[set[str]] = {
        "created_at", "updated_at", "due_date", "priority", "title", "status"
    }

    def validated_sort_field(self) -> str:
        return self.sort_by if self.sort_by in self.ALLOWED_SORT_FIELDS else "created_at"
