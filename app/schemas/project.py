"""Project and project-membership schemas."""
import uuid
from typing import Optional

from pydantic import Field

from app.models.project import ProjectMemberRole
from app.schemas.common import ORMModel
from app.schemas.user import UserRead


class ProjectCreate(ORMModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)


class ProjectUpdate(ORMModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    is_archived: Optional[bool] = None


class ProjectRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str
    is_archived: bool
    owner_id: uuid.UUID


class ProjectDetailRead(ProjectRead):
    owner: UserRead
    member_count: int = 0
    task_count: int = 0


class ProjectMemberAdd(ORMModel):
    user_id: uuid.UUID
    role: ProjectMemberRole = ProjectMemberRole.CONTRIBUTOR


class ProjectMemberUpdate(ORMModel):
    role: ProjectMemberRole


class ProjectMemberRead(ORMModel):
    id: uuid.UUID
    user: UserRead
    role: ProjectMemberRole
