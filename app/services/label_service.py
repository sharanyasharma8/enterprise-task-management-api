"""Label business logic."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.label import Label
from app.models.project import Project
from app.repositories.label_repository import LabelRepository
from app.schemas.label import LabelCreate, LabelUpdate


class LabelService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.labels = LabelRepository(session)

    async def list_for_project(self, project: Project):
        return await self.labels.list_for_project(project.id)

    async def create(self, project: Project, payload: LabelCreate) -> Label:
        existing = await self.labels.get_by_name(project.id, payload.name)
        if existing is not None:
            raise ConflictError("A label with this name already exists in the project.")
        label = Label(project_id=project.id, name=payload.name, color=payload.color)
        self.labels.add(label)
        await self.labels.flush()
        return label

    async def get_or_404(self, label_id: uuid.UUID) -> Label:
        label = await self.labels.get_by_id(label_id)
        if label is None:
            raise NotFoundError("Label not found.")
        return label

    async def update(self, label: Label, payload: LabelUpdate) -> Label:
        data = payload.model_dump(exclude_unset=True)
        for field, value in data.items():
            setattr(label, field, value)
        self.labels.add(label)
        await self.labels.flush()
        return label

    async def delete(self, label: Label) -> None:
        await self.labels.delete(label)
