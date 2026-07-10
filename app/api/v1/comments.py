"""Comment endpoints, nested under tasks."""
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.comment import CommentCreate, CommentRead, CommentUpdate
from app.schemas.common import MessageResponse, PageParams, PaginatedResponse, PaginationMeta
from app.services.comment_service import CommentService
from app.services.project_service import ProjectService
from app.services.task_service import TaskService

router = APIRouter(tags=["Comments"])


@router.get("/tasks/{task_id}/comments", response_model=PaginatedResponse[CommentRead])
async def list_comments(
    task_id: uuid.UUID,
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[CommentRead]:
    task_service = TaskService(db)
    task = await task_service.get_or_404(task_id)
    project_service = ProjectService(db)
    project = await project_service.get_or_404(task.project_id)
    await project_service.assert_can_view(project, current_user)

    page_params = PageParams(page=page, page_size=page_size)
    comment_service = CommentService(db)
    comments, total = await comment_service.list_for_task(task, page_params)
    total_pages = max((total + page_params.page_size - 1) // page_params.page_size, 1)
    return PaginatedResponse(
        data=[CommentRead.model_validate(c) for c in comments],
        pagination=PaginationMeta(
            page=page_params.page,
            page_size=page_params.page_size,
            total_items=total,
            total_pages=total_pages,
            has_next=page_params.page < total_pages,
            has_previous=page_params.page > 1,
        ),
    )


@router.post(
    "/tasks/{task_id}/comments",
    response_model=CommentRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment(
    task_id: uuid.UUID,
    payload: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentRead:
    task_service = TaskService(db)
    task = await task_service.get_or_404(task_id)
    project_service = ProjectService(db)
    project = await project_service.get_or_404(task.project_id)
    await project_service.assert_can_view(project, current_user)

    comment_service = CommentService(db)
    comment = await comment_service.create(current_user, task, payload)
    await db.commit()
    return CommentRead.model_validate(comment)


@router.patch("/comments/{comment_id}", response_model=CommentRead)
async def update_comment(
    comment_id: uuid.UUID,
    payload: CommentUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CommentRead:
    comment_service = CommentService(db)
    comment = await comment_service.get_or_404(comment_id)
    comment = await comment_service.update(current_user, comment, payload)
    await db.commit()
    return CommentRead.model_validate(comment)


@router.delete("/comments/{comment_id}", response_model=MessageResponse)
async def delete_comment(
    comment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    comment_service = CommentService(db)
    comment = await comment_service.get_or_404(comment_id)
    await comment_service.delete(current_user, comment)
    await db.commit()
    return MessageResponse(message="Comment deleted successfully.")
