from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid4())


class MemoryEntry(BaseModel):
    id: str = Field(default_factory=_uuid)
    content: str
    entry_type: Literal[
        "decision",
        "snippet",
        "preference",
        "conversation_summary",
        "note",
        "error_resolution",
        "convention",
    ]
    project_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    source: str | None = None
    metadata: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class Project(BaseModel):
    id: str = Field(default_factory=_uuid)
    name: str
    path: str
    description: str = ""
    languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    conventions: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_utcnow)


class Decision(BaseModel):
    id: str = Field(default_factory=_uuid)
    project_id: str
    title: str
    rationale: str
    alternatives_considered: list[str] = Field(default_factory=list)
    decided_at: datetime = Field(default_factory=_utcnow)


class UserPreference(BaseModel):
    id: str = Field(default_factory=_uuid)
    key: str
    value: str
    scope: Literal["global", "project"]
    project_id: str | None = None
