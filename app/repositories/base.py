"""Generic base repository implementing common async CRUD operations."""
import uuid
from typing import Generic, List, Optional, Sequence, Type, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """Base class providing generic persistence operations for a single model.

    Feature-specific repositories subclass this to add domain-specific
    query methods while reusing the common CRUD surface.
    """

    model: Type[ModelType]

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, id_: uuid.UUID) -> Optional[ModelType]:
        return await self.session.get(self.model, id_)

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 20,
        statement: Optional[Select] = None,
    ) -> Sequence[ModelType]:
        stmt = statement if statement is not None else select(self.model)
        stmt = stmt.offset(offset).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().unique().all()

    async def count(self, statement: Optional[Select] = None) -> int:
        base_stmt = statement if statement is not None else select(self.model)
        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        result = await self.session.execute(count_stmt)
        return result.scalar_one()

    def add(self, instance: ModelType) -> ModelType:
        self.session.add(instance)
        return instance

    async def delete(self, instance: ModelType) -> None:
        await self.session.delete(instance)

    async def flush(self) -> None:
        await self.session.flush()

    async def refresh(self, instance: ModelType, attribute_names: Optional[List[str]] = None) -> None:
        await self.session.refresh(instance, attribute_names=attribute_names)
