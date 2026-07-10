"""Project endpoints: CRUD, membership management, and labels."""
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse, PageParams, PaginatedResponse, PaginationMeta
from app.schemas.label import LabelCreate, LabelRead, LabelUpdate
from app.schemas.project import (
    ProjectCreate,
    ProjectDetailRead,
    ProjectMemberAdd,
    ProjectMemberRead,
    ProjectMemberUpdate,
    ProjectRead,
    ProjectUpdate,
)
from app.services.label_service import LabelService
from app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["Projects"])


async def _to_detail(service: ProjectService, project) -> ProjectDetailRead:
    member_count = await service.projects.member_count(project.id)
    task_count = await service.projects.task_count(project.id)
    return ProjectDetailRead(
        id=project.id,
        name=project.name,
        description=project.description,
        is_archived=project.is_archived,
        owner_id=project.owner_id,
        owner=project.owner,
        member_count=member_count,
        task_count=task_count,
    )


@router.post("", response_model=ProjectDetailRead, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectDetailRead:
    service = ProjectService(db)
    project = await service.create(current_user, payload)
    await db.commit()
    project = await service.get_or_404(project.id)
    return await _to_detail(service, project)


@router.get("", response_model=PaginatedResponse[ProjectRead])
async def list_projects(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[ProjectRead]:
    page_params = PageParams(page=page, page_size=page_size)
    service = ProjectService(db)
    projects, total = await service.list_visible(current_user, page_params)
    total_pages = max((total + page_params.page_size - 1) // page_params.page_size, 1)
    return PaginatedResponse(
        data=[ProjectRead.model_validate(p) for p in projects],
        pagination=PaginationMeta(
            page=page_params.page,
            page_size=page_params.page_size,
            total_items=total,
            total_pages=total_pages,
            has_next=page_params.page < total_pages,
            has_previous=page_params.page > 1,
        ),
    )


@router.get("/{project_id}", response_model=ProjectDetailRead)
async def get_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectDetailRead:
    service = ProjectService(db)
    project = await service.get_or_404(project_id)
    await service.assert_can_view(project, current_user)
    return await _to_detail(service, project)


@router.patch("/{project_id}", response_model=ProjectDetailRead)
async def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectDetailRead:
    service = ProjectService(db)
    project = await service.get_or_404(project_id)
    await service.assert_can_manage(project, current_user)
    project = await service.update(current_user, project, payload)
    await db.commit()
    project = await service.get_or_404(project.id)
    return await _to_detail(service, project)


@router.delete("/{project_id}", response_model=MessageResponse)
async def delete_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    service = ProjectService(db)
    project = await service.get_or_404(project_id)
    await service.assert_can_manage(project, current_user)
    await service.delete(current_user, project)
    await db.commit()
    return MessageResponse(message="Project deleted successfully.")


# --- Membership ---


@router.get("/{project_id}/members", response_model=list[ProjectMemberRead])
async def list_project_members(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectMemberRead]:
    service = ProjectService(db)
    project = await service.get_or_404(project_id)
    await service.assert_can_view(project, current_user)
    members = await service.projects.list_members(project_id)
    return [ProjectMemberRead.model_validate(m) for m in members]


@router.post(
    "/{project_id}/members",
    response_model=ProjectMemberRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_project_member(
    project_id: uuid.UUID,
    payload: ProjectMemberAdd,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectMemberRead:
    service = ProjectService(db)
    project = await service.get_or_404(project_id)
    await service.assert_can_manage(project, current_user)
    member = await service.add_member(current_user, project, payload)
    await db.commit()
    await service.projects.refresh(member, ["user"])
    return ProjectMemberRead.model_validate(member)


@router.patch("/{project_id}/members/{user_id}", response_model=ProjectMemberRead)
async def update_project_member(
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: ProjectMemberUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectMemberRead:
    service = ProjectService(db)
    project = await service.get_or_404(project_id)
    await service.assert_can_manage(project, current_user)
    member = await service.projects.get_member(project_id, user_id)
    if member is None:
        raise NotFoundError("Membership not found.")
    member.role = payload.role
    service.projects.add(member)
    await service.projects.flush()
    await db.commit()
    await service.projects.refresh(member, ["user"])
    return ProjectMemberRead.model_validate(member)


@router.delete("/{project_id}/members/{user_id}", response_model=MessageResponse)
async def remove_project_member(
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    service = ProjectService(db)
    project = await service.get_or_404(project_id)
    await service.assert_can_manage(project, current_user)
    await service.remove_member(current_user, project, user_id)
    await db.commit()
    return MessageResponse(message="Member removed from project.")


# --- Labels (nested under project) ---


@router.get("/{project_id}/labels", response_model=list[LabelRead])
async def list_labels(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[LabelRead]:
    project_service = ProjectService(db)
    project = await project_service.get_or_404(project_id)
    await project_service.assert_can_view(project, current_user)
    label_service = LabelService(db)
    labels = await label_service.list_for_project(project)
    return [LabelRead.model_validate(label) for label in labels]


@router.post("/{project_id}/labels", response_model=LabelRead, status_code=status.HTTP_201_CREATED)
async def create_label(
    project_id: uuid.UUID,
    payload: LabelCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LabelRead:
    project_service = ProjectService(db)
    project = await project_service.get_or_404(project_id)
    await project_service.assert_can_edit_content(project, current_user)
    label_service = LabelService(db)
    label = await label_service.create(project, payload)
    await db.commit()
    return LabelRead.model_validate(label)


@router.patch("/{project_id}/labels/{label_id}", response_model=LabelRead)
async def update_label(
    project_id: uuid.UUID,
    label_id: uuid.UUID,
    payload: LabelUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LabelRead:
    project_service = ProjectService(db)
    project = await project_service.get_or_404(project_id)
    await project_service.assert_can_edit_content(project, current_user)
    label_service = LabelService(db)
    label = await label_service.get_or_404(label_id)
    label = await label_service.update(label, payload)
    await db.commit()
    return LabelRead.model_validate(label)


@router.delete("/{project_id}/labels/{label_id}", response_model=MessageResponse)
async def delete_label(
    project_id: uuid.UUID,
    label_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    project_service = ProjectService(db)
    project = await project_service.get_or_404(project_id)
    await project_service.assert_can_edit_content(project, current_user)
    label_service = LabelService(db)
    label = await label_service.get_or_404(label_id)
    await label_service.delete(label)
    await db.commit()
    return MessageResponse(message="Label deleted successfully.")
