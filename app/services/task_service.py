"""Task business logic: CRUD, assignment, labels, and activity history."""
import uuid
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.activity import TaskActivityType
from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.repositories.task_repository import TaskRepository
from app.schemas.task import TaskCreate, TaskFilterParams, TaskUpdate
from app.services.audit_service import AuditService
from app.services.cache_service import CacheService
from app.workers.tasks import send_task_assignment_notification


def _task_cache_key(task_id: uuid.UUID) -> str:
    return f"task:{task_id}:detail"


def _project_tasks_cache_prefix(project_id: uuid.UUID) -> str:
    return f"project:{project_id}:tasks:"


class TaskService:
    def __init__(self, session: AsyncSession, cache: Optional[CacheService] = None):
        self.session = session
        self.tasks = TaskRepository(session)
        self.audit = AuditService(session)
        self.cache = cache or CacheService()

    async def get_or_404(self, task_id: uuid.UUID) -> Task:
        task = await self.tasks.get_detailed(task_id)
        if task is None:
            raise NotFoundError("Task not found.")
        return task

    async def create(self, actor: User, project: Project, payload: TaskCreate) -> Task:
        labels = await self.tasks.get_labels_by_ids(project.id, payload.label_ids)
        if len(labels) != len(set(payload.label_ids)):
            raise ValidationAppError("One or more label IDs are invalid for this project.")

        task = Task(
            project_id=project.id,
            title=payload.title,
            description=payload.description,
            status=payload.status,
            priority=payload.priority,
            assignee_id=payload.assignee_id,
            created_by_id=actor.id,
            due_date=payload.due_date,
            labels=list(labels),
        )
        self.tasks.add(task)
        await self.tasks.flush()

        self.tasks.add_activity(
            task_id=task.id,
            actor_id=actor.id,
            activity_type=TaskActivityType.CREATED,
            payload={"title": task.title},
        )
        await self.tasks.flush()

        if task.assignee_id:
            send_task_assignment_notification.delay(str(task.id), str(task.assignee_id))

        await self.cache.delete_by_prefix(_project_tasks_cache_prefix(project.id))
        self.audit.record(
            actor_id=actor.id, action="task.created", resource_type="task", resource_id=str(task.id)
        )
        return await self.get_or_404(task.id)

    async def list_for_project(self, project: Project, filters: TaskFilterParams) -> tuple[list[Task], int]:
        statement = self.tasks.build_filtered_statement(project.id, filters)
        tasks = await self.tasks.list(offset=filters.offset, limit=filters.page_size, statement=statement)
        total = await self.tasks.count(statement)
        return list(tasks), total

    async def update(self, actor: User, task: Task, payload: TaskUpdate) -> Task:
        data = payload.model_dump(exclude_unset=True)
        label_ids = data.pop("label_ids", None)

        previous_status = task.status
        previous_priority = task.priority
        previous_assignee = task.assignee_id

        for field, value in data.items():
            setattr(task, field, value)

        if label_ids is not None:
            labels = await self.tasks.get_labels_by_ids(task.project_id, label_ids)
            if len(labels) != len(set(label_ids)):
                raise ValidationAppError("One or more label IDs are invalid for this project.")
            task.labels = list(labels)

        self.tasks.add(task)
        await self.tasks.flush()

        if "status" in data and data["status"] != previous_status:
            self.tasks.add_activity(
                task_id=task.id,
                actor_id=actor.id,
                activity_type=TaskActivityType.STATUS_CHANGED,
                payload={"from": previous_status.value, "to": task.status.value},
            )
        if "priority" in data and data["priority"] != previous_priority:
            self.tasks.add_activity(
                task_id=task.id,
                actor_id=actor.id,
                activity_type=TaskActivityType.PRIORITY_CHANGED,
                payload={"from": previous_priority.value, "to": task.priority.value},
            )
        if "assignee_id" in data and data["assignee_id"] != previous_assignee:
            activity_type = (
                TaskActivityType.ASSIGNED if data["assignee_id"] else TaskActivityType.UNASSIGNED
            )
            self.tasks.add_activity(
                task_id=task.id,
                actor_id=actor.id,
                activity_type=activity_type,
                payload={"assignee_id": str(data["assignee_id"]) if data["assignee_id"] else None},
            )
            if data["assignee_id"]:
                send_task_assignment_notification.delay(str(task.id), str(data["assignee_id"]))
        if "due_date" in data:
            self.tasks.add_activity(
                task_id=task.id,
                actor_id=actor.id,
                activity_type=TaskActivityType.DUE_DATE_CHANGED,
                payload={"due_date": data["due_date"].isoformat() if data["due_date"] else None},
            )

        await self.tasks.flush()
        await self.cache.delete(_task_cache_key(task.id))
        await self.cache.delete_by_prefix(_project_tasks_cache_prefix(task.project_id))
        self.audit.record(
            actor_id=actor.id, action="task.updated", resource_type="task", resource_id=str(task.id)
        )
        return await self.get_or_404(task.id)

    async def delete(self, actor: User, task: Task) -> None:
        project_id = task.project_id
        await self.tasks.delete(task)
        await self.cache.delete(_task_cache_key(task.id))
        await self.cache.delete_by_prefix(_project_tasks_cache_prefix(project_id))
        self.audit.record(
            actor_id=actor.id, action="task.deleted", resource_type="task", resource_id=str(task.id)
        )

    async def list_activity(self, task: Task):
        return await self.tasks.list_activities(task.id)
