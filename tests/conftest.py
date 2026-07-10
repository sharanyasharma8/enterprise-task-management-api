"""Shared pytest fixtures: isolated in-memory DB engine, app, and HTTP client."""
import os
import uuid
from typing import AsyncGenerator

os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only-do-not-use-in-prod")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("ENVIRONMENT", "test")

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.db import session as db_session
from app.models import Base
from app.models.user import UserRole


@pytest_asyncio.fixture
async def engine():
    test_engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield test_engine
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await test_engine.dispose()


@pytest_asyncio.fixture
async def db_session_maker(engine):
    return async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def db(db_session_maker) -> AsyncGenerator[AsyncSession, None]:
    async with db_session_maker() as session:
        yield session


@pytest_asyncio.fixture
async def app(db_session_maker):
    """Builds the FastAPI app with the DB dependency overridden to use the test engine."""
    from app.main import app as fastapi_app

    async def _override_get_db():
        async with db_session_maker() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    fastapi_app.dependency_overrides[db_session.get_db] = _override_get_db
    yield fastapi_app
    fastapi_app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(app) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture
async def register_user(client):
    """Factory fixture: registers a user and returns (user_data, tokens, headers)."""

    async def _register(
        email: str | None = None,
        password: str = "SecurePass123!",
        full_name: str = "Test User",
    ):
        email = email or f"user-{uuid.uuid4().hex[:10]}@example.com"
        response = await client.post(
            "/api/v1/auth/register",
            json={"email": email, "full_name": full_name, "password": password},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        access_token = body["tokens"]["access_token"]
        headers = {"Authorization": f"Bearer {access_token}"}
        return body, headers

    return _register


@pytest_asyncio.fixture
async def promote_to_admin(db_session_maker):
    async def _promote(user_id: str):
        async with db_session_maker() as session:
            from sqlalchemy import select

            from app.models.user import User

            result = await session.execute(select(User).where(User.id == uuid.UUID(user_id)))
            user = result.scalar_one()
            user.role = UserRole.ADMIN
            session.add(user)
            await session.commit()

    return _promote
