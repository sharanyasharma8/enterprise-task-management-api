"""Project business logic: CRUD, ownership, and membership management."""
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.models.project import Project, ProjectMember, ProjectMemberRole
from app.models.user import User, UserRole
from app.repositories.project_repository import ProjectRepository
from app.repositories.user_repository import UserRepository
from app.schemas.common import PageParams
from app.schemas.project import ProjectCreate, ProjectMemberAdd, ProjectUpdate
from app.services.audit_service import AuditService
from app.services.cache_service import CacheService


def _project_cache_key(project_id: uuid.UUID) -> str:
    return f"project:{project_id}:detail"


class ProjectService:
    def __init__(self, session: AsyncSession, cache: CacheService | None = None):
        self.session = session
        self.projects = ProjectRepository(session)
        self.users = UserRepository(session)
        self.audit = AuditService(session)
        self.cache = cache or CacheService()

    async def get_or_404(self, project_id: uuid.UUID) -> Project:
        project = await self.projects.get_with_owner(project_id)
        if project is None:
            raise NotFoundError("Project not found.")
        return project

    async def assert_can_view(self, project: Project, user: User) -> None:
        if user.role == UserRole.ADMIN or project.owner_id == user.id:
            return
        member = await self.projects.get_member(project.id, user.id)
        if member is None:
            raise AuthorizationError("You do not have access to this project.")

    async def assert_can_manage(self, project: Project, user: User) -> None:
        """Manage = update project settings, membership, and delete."""
        if user.role == UserRole.ADMIN or project.owner_id == user.id:
            return
        member = await self.projects.get_member(project.id, user.id)
        if member is None or member.role != ProjectMemberRole.OWNER:
            raise AuthorizationError("You do not have permission to manage this project.")

    async def assert_can_edit_content(self, project: Project, user: User) -> None:
        """Edit content = create/update tasks, comments, labels within the project."""
        if user.role in (UserRole.ADMIN, UserRole.MANAGER) or project.owner_id == user.id:
            return
        member = await self.projects.get_member(project.id, user.id)
        if member is None or member.role == ProjectMemberRole.VIEWER:
            raise AuthorizationError("You do not have permission to modify this project's content.")

    async def create(self, owner: User, payload: ProjectCreate) -> Project:
        project = Project(name=payload.name, description=payload.description, owner_id=owner.id)
        self.projects.add(project)
        await self.projects.flush()

        # Owner is implicitly a project member with the OWNER role.
        self.projects.add_member(
            ProjectMember(project_id=project.id, user_id=owner.id, role=ProjectMemberRole.OWNER)
        )
        await self.projects.flush()

        self.audit.record(
            actor_id=owner.id, action="project.created", resource_type="project", resource_id=str(project.id)
        )
        return project

    async def list_visible(self, user: User, page_params: PageParams) -> tuple[list[Project], int]:
        statement = self.projects.visible_to_user_statement(user.id, user.role == UserRole.ADMIN)
        projects = await self.projects.list(
            offset=page_params.offset, limit=page_params.page_size, statement=statement
        )
        total = await self.projects.count(statement)
        return list(projects), total

    async def update(self, actor: User, project: Project, payload: ProjectUpdate) -> Project:
        data = payload.model_dump(exclude_unset=True)
        for field, value in data.items():
            setattr(project, field, value)
        self.projects.add(project)
        await self.projects.flush()
        await self.cache.delete(_project_cache_key(project.id))
        self.audit.record(
            actor_id=actor.id, action="project.updated", resource_type="project", resource_id=str(project.id)
        )
        return project

    async def delete(self, actor: User, project: Project) -> None:
        await self.projects.delete(project)
        await self.cache.delete(_project_cache_key(project.id))
        self.audit.record(
            actor_id=actor.id, action="project.deleted", resource_type="project", resource_id=str(project.id)
        )

    async def add_member(self, actor: User, project: Project, payload: ProjectMemberAdd) -> ProjectMember:
        target_user = await self.users.get_by_id(payload.user_id)
        if target_user is None:
            raise NotFoundError("User not found.")

        existing = await self.projects.get_member(project.id, payload.user_id)
        if existing is not None:
            raise ConflictError("User is already a member of this project.")

        member = ProjectMember(project_id=project.id, user_id=payload.user_id, role=payload.role)
        self.projects.add_member(member)
        await self.projects.flush()
        self.audit.record(
            actor_id=actor.id,
            action="project.member_added",
            resource_type="project",
            resource_id=str(project.id),
            metadata={"user_id": str(payload.user_id), "role": payload.role.value},
        )
        return member

    async def remove_member(self, actor: User, project: Project, user_id: uuid.UUID) -> None:
        member = await self.projects.get_member(project.id, user_id)
        if member is None:
            raise NotFoundError("Membership not found.")
        if project.owner_id == user_id:
            raise ConflictError("Cannot remove the project owner from its membership.")
        await self.projects.remove_member(member)
        self.audit.record(
            actor_id=actor.id,
            action="project.member_removed",
            resource_type="project",
            resource_id=str(project.id),
            metadata={"user_id": str(user_id)},
        )
