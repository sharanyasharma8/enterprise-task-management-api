"""Shared FastAPI dependencies: DB session, current user, RBAC guards."""
import uuid
from typing import Callable

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import TokenError, decode_token
from app.db.session import get_db
from app.models.user import User, UserRole
from app.repositories.user_repository import UserRepository

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


async def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not token:
        raise AuthenticationError("Not authenticated. Provide a valid bearer token.")

    try:
        payload = decode_token(token)
    except TokenError as exc:
        raise AuthenticationError(str(exc)) from exc

    if payload.get("type") != "access":
        raise AuthenticationError("Provided token is not an access token.")

    user_id = payload.get("sub")
    if not user_id:
        raise AuthenticationError("Token is missing a subject claim.")

    users = UserRepository(db)
    user = await users.get_by_id(uuid.UUID(user_id))
    if user is None or not user.is_active:
        raise AuthenticationError("User account is not available.")
    return user


def require_roles(*allowed_roles: UserRole) -> Callable:
    """Dependency factory enforcing that the current user holds one of the given roles."""

    async def _dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise AuthorizationError(
                f"This action requires one of the following roles: "
                f"{', '.join(role.value for role in allowed_roles)}."
            )
        return current_user

    return _dependency


require_admin = require_roles(UserRole.ADMIN)
