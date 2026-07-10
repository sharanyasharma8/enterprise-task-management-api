"""Project and project-membership persistence operations."""
import uuid
from typing import Optional, Sequence

from sqlalchemy import Select, func, select
from sqlalchemy.orm import selectinload

from app.models.project import Project, ProjectMember
from app.models.task import Task
from app.repositories.base import BaseRepository


class ProjectRepository(BaseRepository[Project]):
    model = Project

    async def get_with_owner(self, project_id: uuid.UUID) -> Optional[Project]:
        stmt = (
            select(Project)
            .where(Project.id == project_id)
            .options(selectinload(Project.owner))
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    def visible_to_user_statement(self, user_id: uuid.UUID, is_admin: bool) -> Select:
        """Projects a user can see: owned, is a member of, or all (if admin)."""
        if is_admin:
            return select(Project)
        member_project_ids = select(ProjectMember.project_id).where(
            ProjectMember.user_id == user_id
        )
        return select(Project).where(
            (Project.owner_id == user_id) | (Project.id.in_(member_project_ids))
        )

    async def get_member(
        self, project_id: uuid.UUID, user_id: uuid.UUID
    ) -> Optional[ProjectMember]:
        stmt = select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_members(self, project_id: uuid.UUID) -> Sequence[ProjectMember]:
        stmt = (
            select(ProjectMember)
            .where(ProjectMember.project_id == project_id)
            .options(selectinload(ProjectMember.user))
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def member_count(self, project_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(ProjectMember.project_id == project_id)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def task_count(self, project_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(Task.project_id == project_id)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    def add_member(self, member: ProjectMember) -> ProjectMember:
        self.session.add(member)
        return member

    async def remove_member(self, member: ProjectMember) -> None:
        await self.session.delete(member)
