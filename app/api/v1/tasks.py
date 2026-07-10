"""Task endpoints: CRUD, filtering/sorting/pagination, and activity history."""
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.task import TaskPriority, TaskStatus
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedResponse, PaginationMeta
from app.schemas.task import (
    TaskActivityRead,
    TaskCreate,
    TaskFilterParams,
    TaskRead,
    TaskUpdate,
)
from app.services.project_service import ProjectService
from app.services.task_service import TaskService

router = APIRouter(tags=["Tasks"])


@router.post(
    "/projects/{project_id}/tasks",
    response_model=TaskRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_task(
    project_id: uuid.UUID,
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskRead:
    project_service = ProjectService(db)
    project = await project_service.get_or_404(project_id)
    await project_service.assert_can_edit_content(project, current_user)

    task_service = TaskService(db)
    task = await task_service.create(current_user, project, payload)
    await db.commit()
    return TaskRead.model_validate(task)


@router.get("/projects/{project_id}/tasks", response_model=PaginatedResponse[TaskRead])
async def list_tasks(
    project_id: uuid.UUID,
    page: int = 1,
    page_size: int = 20,
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = None,
    assignee_id: uuid.UUID | None = None,
    label_id: uuid.UUID | None = None,
    search: str | None = None,
    sort_by: str = "created_at",
    sort_order: str = Query(default="desc", pattern=r"^(asc|desc)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TaskRead]:
    project_service = ProjectService(db)
    project = await project_service.get_or_404(project_id)
    await project_service.assert_can_view(project, current_user)

    filters = TaskFilterParams(
        page=page,
        page_size=page_size,
        status=status_filter,
        priority=priority,
        assignee_id=assignee_id,
        label_id=label_id,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    task_service = TaskService(db)
    tasks, total = await task_service.list_for_project(project, filters)
    total_pages = max((total + filters.page_size - 1) // filters.page_size, 1)
    return PaginatedResponse(
        data=[TaskRead.model_validate(t) for t in tasks],
        pagination=PaginationMeta(
            page=filters.page,
            page_size=filters.page_size,
            total_items=total,
            total_pages=total_pages,
            has_next=filters.page < total_pages,
            has_previous=filters.page > 1,
        ),
    )


@router.get("/tasks/{task_id}", response_model=TaskRead)
async def get_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskRead:
    task_service = TaskService(db)
    task = await task_service.get_or_404(task_id)
    project_service = ProjectService(db)
    project = await project_service.get_or_404(task.project_id)
    await project_service.assert_can_view(project, current_user)
    return TaskRead.model_validate(task)


@router.patch("/tasks/{task_id}", response_model=TaskRead)
async def update_task(
    task_id: uuid.UUID,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskRead:
    task_service = TaskService(db)
    task = await task_service.get_or_404(task_id)
    project_service = ProjectService(db)
    project = await project_service.get_or_404(task.project_id)
    await project_service.assert_can_edit_content(project, current_user)
    task = await task_service.update(current_user, task, payload)
    await db.commit()
    return TaskRead.model_validate(task)


@router.delete("/tasks/{task_id}", response_model=MessageResponse)
async def delete_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    task_service = TaskService(db)
    task = await task_service.get_or_404(task_id)
    project_service = ProjectService(db)
    project = await project_service.get_or_404(task.project_id)
    await project_service.assert_can_edit_content(project, current_user)
    await task_service.delete(current_user, task)
    await db.commit()
    return MessageResponse(message="Task deleted successfully.")


@router.get("/tasks/{task_id}/activity", response_model=list[TaskActivityRead])
async def get_task_activity(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TaskActivityRead]:
    task_service = TaskService(db)
    task = await task_service.get_or_404(task_id)
    project_service = ProjectService(db)
    project = await project_service.get_or_404(task.project_id)
    await project_service.assert_can_view(project, current_user)
    activities = await task_service.list_activity(task)
    return [TaskActivityRead.model_validate(a) for a in activities]
