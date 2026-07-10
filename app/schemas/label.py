"""Label schemas."""
import uuid

from pydantic import Field

from app.schemas.common import ORMModel


class LabelCreate(ORMModel):
    name: str = Field(min_length=1, max_length=100)
    color: str = Field(default="#6B7280", pattern=r"^#[0-9A-Fa-f]{6}$")


class LabelUpdate(ORMModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")


class LabelRead(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    color: str
