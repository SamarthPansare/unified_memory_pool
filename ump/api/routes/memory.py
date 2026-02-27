from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel

from ump.core.models import MemoryEntry

router = APIRouter()

# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------

_EntryType = Literal[
    "decision",
    "snippet",
    "preference",
    "conversation_summary",
    "note",
    "error_resolution",
    "convention",
]


class CreateMemoryRequest(BaseModel):
    content: str
    entry_type: _EntryType
    project_id: str | None = None
    tags: list[str] = []
    source: str | None = None
    metadata: dict = {}


class SearchRequest(BaseModel):
    query: str
    project_id: str | None = None
    entry_type: _EntryType | None = None
    top_k: int = 10


class UpdateMemoryRequest(BaseModel):
    content: str | None = None
    metadata: dict | None = None
    tags: list[str] | None = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/memory", response_model=MemoryEntry, status_code=status.HTTP_201_CREATED)
async def create_memory(body: CreateMemoryRequest, request: Request) -> MemoryEntry:
    """Create and persist a new memory entry."""
    entry = MemoryEntry(
        content=body.content,
        entry_type=body.entry_type,
        project_id=body.project_id,
        tags=body.tags,
        source=body.source,
        metadata=body.metadata,
    )
    return request.app.state.memory_store.add(entry)


@router.post("/memory/search", response_model=list[MemoryEntry])
async def search_memory(body: SearchRequest, request: Request) -> list[MemoryEntry]:
    """Perform semantic search over stored memory entries."""
    return request.app.state.memory_store.search(
        query=body.query,
        project_id=body.project_id,
        entry_type=body.entry_type,
        top_k=body.top_k,
    )


@router.get("/memory/recent", response_model=list[MemoryEntry])
async def recent_memory(
    request: Request,
    project_id: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=200),
) -> list[MemoryEntry]:
    """Return the most recently created memory entries."""
    return request.app.state.memory_store.list_recent(
        project_id=project_id,
        limit=limit,
    )


@router.get("/memory/{memory_id}", response_model=MemoryEntry)
async def get_memory(memory_id: str, request: Request) -> MemoryEntry:
    """Retrieve a single memory entry by ID."""
    entry = request.app.state.memory_store.get(memory_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory entry not found")
    return entry


@router.put("/memory/{memory_id}", response_model=MemoryEntry)
async def update_memory(
    memory_id: str, body: UpdateMemoryRequest, request: Request
) -> MemoryEntry:
    """Update content, metadata, or tags on an existing memory entry."""
    updated = request.app.state.memory_store.update(
        memory_id,
        content=body.content,
        metadata=body.metadata,
        tags=body.tags,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory entry not found")
    return updated


@router.delete("/memory/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(memory_id: str, request: Request) -> None:
    """Delete a memory entry by ID."""
    deleted = request.app.state.memory_store.delete(memory_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory entry not found")
