from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=10000)
    visibility: Literal["private", "shared"] = "private"


class ProjectRead(ProjectWrite):
    id: UUID
    owner_id: UUID
    archived: bool


class ProgressWrite(BaseModel):
    done: bool
