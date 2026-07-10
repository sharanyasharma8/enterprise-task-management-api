"""Task persistence operations, including filtering/search/sort and activity log."""
import uuid
from typing import Optional, Sequence

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import selectinload

from app.models.activity import TaskActivity, TaskActivityType
from app.models.label import Label, task_labels
from app.models.task import Task
from app.repositories.base import BaseRepository
from app.schemas.task import TaskFilterParams


class TaskRepository(BaseRepository[Task]):
    model = Task

    def _base_options(self, stmt: Select) -> Select:
        return stmt.options(
            selectinload(Task.assignee),
            selectinload(Task.created_by),
            selectinload(Task.labels),
        )

    async def get_detailed(self, task_id: uuid.UUID) -> Optional[Task]:
        stmt = self._base_options(select(Task).where(Task.id == task_id))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    def build_filtered_statement(
        self, project_id: uuid.UUID, filters: TaskFilterParams
    ) -> Select:
        stmt = select(Task).where(Task.project_id == project_id)

        if filters.status is not None:
            stmt = stmt.where(Task.status == filters.status)
        if filters.priority is not None:
            stmt = stmt.where(Task.priority == filters.priority)
        if filters.assignee_id is not None:
            stmt = stmt.where(Task.assignee_id == filters.assignee_id)
        if filters.label_id is not None:
            stmt = stmt.join(task_labels, task_labels.c.task_id == Task.id).where(
                task_labels.c.label_id == filters.label_id
            )
        if filters.search:
            pattern = f"%{filters.search.strip()}%"
            stmt = stmt.where(
                or_(Task.title.ilike(pattern), Task.description.ilike(pattern))
            )

        sort_field = getattr(Task, filters.validated_sort_field())
        stmt = stmt.order_by(sort_field.desc() if filters.sort_order == "desc" else sort_field.asc())
        return self._base_options(stmt)

    async def get_labels_by_ids(
        self, project_id: uuid.UUID, label_ids: list[uuid.UUID]
    ) -> Sequence[Label]:
        if not label_ids:
            return []
        stmt = select(Label).where(Label.project_id == project_id, Label.id.in_(label_ids))
        result = await self.session.execute(stmt)
        return result.scalars().all()

    def add_activity(
        self,
        *,
        task_id: uuid.UUID,
        actor_id: Optional[uuid.UUID],
        activity_type: TaskActivityType,
        payload: dict,
    ) -> TaskActivity:
        activity = TaskActivity(
            task_id=task_id,
            actor_id=actor_id,
            activity_type=activity_type,
            payload=payload,
        )
        self.session.add(activity)
        return activity

    async def list_activities(self, task_id: uuid.UUID) -> Sequence[TaskActivity]:
        stmt = (
            select(TaskActivity)
            .where(TaskActivity.task_id == task_id)
            .options(selectinload(TaskActivity.actor))
            .order_by(TaskActivity.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()
