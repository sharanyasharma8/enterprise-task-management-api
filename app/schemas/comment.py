"""Comment schemas."""
import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import ORMModel
from app.schemas.user import UserRead


class CommentCreate(ORMModel):
    body: str = Field(min_length=1, max_length=10_000)


class CommentUpdate(ORMModel):
    body: str = Field(min_length=1, max_length=10_000)


class CommentRead(ORMModel):
    id: uuid.UUID
    task_id: uuid.UUID
    body: str
    author: UserRead
    created_at: datetime
    updated_at: datetime
