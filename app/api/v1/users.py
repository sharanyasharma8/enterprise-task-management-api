"""User management endpoints: self-service profile + admin management."""
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import MessageResponse, PageParams, PaginatedResponse, PaginationMeta
from app.schemas.user import UserRead, UserRoleUpdate, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserRead)
async def get_my_profile(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)


@router.patch("/me", response_model=UserRead)
async def update_my_profile(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    service = UserService(db)
    # Users may not deactivate themselves via this endpoint.
    payload = payload.model_copy(update={"is_active": None})
    user = await service.update_profile(current_user, payload)
    await db.commit()
    return UserRead.model_validate(user)


@router.get("", response_model=PaginatedResponse[UserRead], dependencies=[Depends(require_admin)])
async def list_users(
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[UserRead]:
    page_params = PageParams(page=page, page_size=page_size)
    service = UserService(db)
    users, total = await service.list_users(page_params)
    total_pages = max((total + page_params.page_size - 1) // page_params.page_size, 1)
    return PaginatedResponse(
        data=[UserRead.model_validate(u) for u in users],
        pagination=PaginationMeta(
            page=page_params.page,
            page_size=page_params.page_size,
            total_items=total,
            total_pages=total_pages,
            has_next=page_params.page < total_pages,
            has_previous=page_params.page > 1,
        ),
    )


@router.get("/{user_id}", response_model=UserRead, dependencies=[Depends(require_admin)])
async def get_user(user_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> UserRead:
    service = UserService(db)
    user = await service.get_or_404(user_id)
    return UserRead.model_validate(user)


@router.patch("/{user_id}/role", response_model=UserRead, dependencies=[Depends(require_admin)])
async def update_user_role(
    user_id: uuid.UUID,
    payload: UserRoleUpdate,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> UserRead:
    service = UserService(db)
    user = await service.update_role(current_user.id, user_id, payload.role)
    await db.commit()
    return UserRead.model_validate(user)


@router.delete(
    "/{user_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_admin)],
)
async def deactivate_user(
    user_id: uuid.UUID,
    current_user: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    service = UserService(db)
    await service.deactivate(current_user.id, user_id)
    await db.commit()
    return MessageResponse(message="User has been deactivated.")
