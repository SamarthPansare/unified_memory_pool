from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/health")
async def health(request: Request) -> dict:
    """Return service liveness status and basic store statistics."""
    memory_store = request.app.state.memory_store
    return {
        "status": "ok",
        "memory_count": memory_store.count(),
        "data_dir": request.app.state.data_dir,
    }
