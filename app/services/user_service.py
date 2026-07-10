"""User profile and administrative management."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository
from app.schemas.common import PageParams
from app.schemas.user import UserUpdate
from app.services.audit_service import AuditService


class UserService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.users = UserRepository(session)
        self.audit = AuditService(session)

    async def get_or_404(self, user_id: uuid.UUID) -> User:
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        return user

    async def list_users(self, page_params: PageParams) -> tuple[list[User], int]:
        users = await self.users.list(offset=page_params.offset, limit=page_params.page_size)
        total = await self.users.count()
        return list(users), total

    async def update_profile(self, user: User, payload: UserUpdate) -> User:
        data = payload.model_dump(exclude_unset=True)
        for field, value in data.items():
            setattr(user, field, value)
        self.users.add(user)
        await self.users.flush()
        return user

    async def update_role(self, actor_id: uuid.UUID, user_id: uuid.UUID, role: UserRole) -> User:
        user = await self.get_or_404(user_id)
        user.role = role
        self.users.add(user)
        await self.users.flush()
        self.audit.record(
            actor_id=actor_id,
            action="user.role_updated",
            resource_type="user",
            resource_id=str(user.id),
            metadata={"new_role": role.value},
        )
        return user

    async def deactivate(self, actor_id: uuid.UUID, user_id: uuid.UUID) -> User:
        user = await self.get_or_404(user_id)
        user.is_active = False
        self.users.add(user)
        await self.users.flush()
        self.audit.record(
            actor_id=actor_id, action="user.deactivated", resource_type="user", resource_id=str(user.id)
        )
        return user
