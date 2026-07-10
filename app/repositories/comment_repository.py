"""Comment persistence operations."""
import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.comment import Comment
from app.repositories.base import BaseRepository


class CommentRepository(BaseRepository[Comment]):
    model = Comment

    async def list_for_task(
        self, task_id: uuid.UUID, offset: int = 0, limit: int = 20
    ) -> Sequence[Comment]:
        stmt = (
            select(Comment)
            .where(Comment.task_id == task_id)
            .options(selectinload(Comment.author))
            .order_by(Comment.created_at.asc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def count_for_task(self, task_id: uuid.UUID) -> int:
        from sqlalchemy import func

        stmt = select(func.count()).where(Comment.task_id == task_id)
        result = await self.session.execute(stmt)
        return result.scalar_one()
