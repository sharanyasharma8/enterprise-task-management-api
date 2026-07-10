"""Authentication business logic."""
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import RefreshToken, User, UserRole
from app.repositories.user_repository import RefreshTokenRepository, UserRepository
from app.schemas.auth import TokenPair
from app.services.audit_service import AuditService


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)
        self.audit = AuditService(session)

    async def register(self, email: str, full_name: str, password: str) -> User:
        existing = await self.users.get_by_email(email)
        if existing is not None:
            raise ConflictError("A user with this email already exists.")

        user = User(
            email=email.lower(),
            full_name=full_name,
            hashed_password=hash_password(password),
            role=UserRole.MEMBER,
            is_active=True,
        )
        self.users.add(user)
        await self.users.flush()
        self.audit.record(
            actor_id=user.id, action="user.register", resource_type="user", resource_id=str(user.id)
        )
        return user

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.users.get_by_email(email)
        if user is None or not verify_password(password, user.hashed_password):
            raise AuthenticationError("Invalid email or password.")
        if not user.is_active:
            raise AuthenticationError("This account has been deactivated.")
        return user

    async def issue_token_pair(self, user: User) -> TokenPair:
        access_token, _, _ = create_access_token(subject=str(user.id), role=user.role.value)
        refresh_token, jti, expires_at = create_refresh_token(subject=str(user.id))

        self.refresh_tokens.add(
            RefreshToken(user_id=user.id, jti=jti, expires_at=expires_at)
        )
        await self.refresh_tokens.flush()

        return TokenPair(access_token=access_token, refresh_token=refresh_token)

    async def login(self, email: str, password: str) -> tuple[User, TokenPair]:
        user = await self.authenticate(email, password)
        tokens = await self.issue_token_pair(user)
        self.audit.record(actor_id=user.id, action="user.login", resource_type="user", resource_id=str(user.id))
        return user, tokens

    async def refresh(self, refresh_token: str) -> TokenPair:
        try:
            payload = decode_token(refresh_token)
        except TokenError as exc:
            raise AuthenticationError(str(exc)) from exc

        if payload.get("type") != "refresh":
            raise AuthenticationError("Provided token is not a refresh token.")

        jti = payload.get("jti")
        stored = await self.refresh_tokens.get_by_jti(jti) if jti else None
        if stored is None or stored.is_revoked:
            raise AuthenticationError("Refresh token has been revoked or does not exist.")
        expires_at = stored.expires_at
        if expires_at.tzinfo is None:
            # SQLite (used in tests) does not preserve timezone info; assume UTC.
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < datetime.now(timezone.utc):
            raise AuthenticationError("Refresh token has expired.")

        user = await self.users.get_by_id(stored.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User account is not available.")

        # Rotate: revoke the used refresh token, issue a fresh pair.
        await self.refresh_tokens.revoke(stored)
        tokens = await self.issue_token_pair(user)
        return tokens

    async def logout(self, refresh_token: str) -> None:
        try:
            payload = decode_token(refresh_token)
        except TokenError as exc:
            raise AuthenticationError(str(exc)) from exc

        jti = payload.get("jti")
        stored = await self.refresh_tokens.get_by_jti(jti) if jti else None
        if stored is not None and not stored.is_revoked:
            await self.refresh_tokens.revoke(stored)
        self.audit.record(
            actor_id=payload.get("sub"), action="user.logout", resource_type="user"
        )

    async def request_password_reset(self, email: str) -> Optional[str]:
        """Mocked password reset: returns a reset token if the user exists.

        In production this token would be emailed to the user rather than
        returned directly. It is returned here (and never persisted) purely
        to keep the flow self-contained without an email provider.
        """
        user = await self.users.get_by_email(email)
        if user is None:
            # Do not reveal whether the email exists.
            return None
        reset_token, _, _ = create_access_token(subject=str(user.id), role="password_reset")
        self.audit.record(
            actor_id=user.id, action="user.password_reset_requested", resource_type="user", resource_id=str(user.id)
        )
        return reset_token

    async def confirm_password_reset(self, reset_token: str, new_password: str) -> None:
        try:
            payload = decode_token(reset_token)
        except TokenError as exc:
            raise AuthenticationError("Invalid or expired reset token.") from exc

        user_id = payload.get("sub")
        user = await self.users.get_by_id(uuid.UUID(user_id)) if user_id else None
        if user is None:
            raise NotFoundError("User not found.")

        user.hashed_password = hash_password(new_password)
        self.users.add(user)
        await self.refresh_tokens.revoke_all_for_user(user.id)
        self.audit.record(
            actor_id=user.id, action="user.password_reset_confirmed", resource_type="user", resource_id=str(user.id)
        )
