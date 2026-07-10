"""Comment business logic."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError, NotFoundError
from app.models.activity import TaskActivityType
from app.models.comment import Comment
from app.models.task import Task
from app.models.user import User, UserRole
from app.repositories.comment_repository import CommentRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.comment import CommentCreate, CommentUpdate
from app.schemas.common import PageParams
from app.services.audit_service import AuditService


class CommentService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.comments = CommentRepository(session)
        self.tasks = TaskRepository(session)
        self.audit = AuditService(session)

    async def list_for_task(self, task: Task, page_params: PageParams):
        comments = await self.comments.list_for_task(
            task.id, offset=page_params.offset, limit=page_params.page_size
        )
        total = await self.comments.count_for_task(task.id)
        return list(comments), total

    async def create(self, actor: User, task: Task, payload: CommentCreate) -> Comment:
        comment = Comment(task_id=task.id, author_id=actor.id, body=payload.body)
        self.comments.add(comment)
        await self.comments.flush()
        await self.comments.refresh(comment, ["author", "created_at", "updated_at"])

        self.tasks.add_activity(
            task_id=task.id,
            actor_id=actor.id,
            activity_type=TaskActivityType.COMMENT_ADDED,
            payload={"comment_id": str(comment.id)},
        )
        await self.tasks.flush()

        self.audit.record(
            actor_id=actor.id, action="comment.created", resource_type="comment", resource_id=str(comment.id)
        )
        return comment

    async def get_or_404(self, comment_id: uuid.UUID) -> Comment:
        comment = await self.comments.get_by_id(comment_id)
        if comment is None:
            raise NotFoundError("Comment not found.")
        return comment

    async def assert_can_modify(self, comment: Comment, actor: User) -> None:
        if actor.role == UserRole.ADMIN or comment.author_id == actor.id:
            return
        raise AuthorizationError("You can only modify your own comments.")

    async def update(self, actor: User, comment: Comment, payload: CommentUpdate) -> Comment:
        await self.assert_can_modify(comment, actor)
        comment.body = payload.body
        self.comments.add(comment)
        await self.comments.flush()
        await self.comments.refresh(comment, ["author", "updated_at"])
        return comment

    async def delete(self, actor: User, comment: Comment) -> None:
        await self.assert_can_modify(comment, actor)
        await self.comments.delete(comment)
        self.audit.record(
            actor_id=actor.id, action="comment.deleted", resource_type="comment", resource_id=str(comment.id)
        )
