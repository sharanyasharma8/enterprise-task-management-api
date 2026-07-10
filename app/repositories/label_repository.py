"""Label persistence operations."""
import uuid
from typing import Optional, Sequence

from sqlalchemy import select

from app.models.label import Label
from app.repositories.base import BaseRepository


class LabelRepository(BaseRepository[Label]):
    model = Label

    async def list_for_project(self, project_id: uuid.UUID) -> Sequence[Label]:
        stmt = select(Label).where(Label.project_id == project_id).order_by(Label.name)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_by_name(self, project_id: uuid.UUID, name: str) -> Optional[Label]:
        stmt = select(Label).where(Label.project_id == project_id, Label.name == name)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()
