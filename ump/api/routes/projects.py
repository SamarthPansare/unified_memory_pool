from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from ump.core.models import Project

router = APIRouter()

# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------


class CreateProjectRequest(BaseModel):
    name: str
    path: str
    description: str = ""
    languages: list[str] = []
    frameworks: list[str] = []
    conventions: dict = {}


class UpdateProjectRequest(BaseModel):
    name: str | None = None
    path: str | None = None
    description: str | None = None
    languages: list[str] | None = None
    frameworks: list[str] | None = None
    conventions: dict | None = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/projects", response_model=Project, status_code=status.HTTP_201_CREATED)
async def create_project(body: CreateProjectRequest, request: Request) -> Project:
    """Register a new project in the structured store."""
    project = Project(
        name=body.name,
        path=body.path,
        description=body.description,
        languages=body.languages,
        frameworks=body.frameworks,
        conventions=body.conventions,
    )
    return request.app.state.structured_store.create_project(project)


@router.get("/projects", response_model=list[Project])
async def list_projects(request: Request) -> list[Project]:
    """Return all registered projects."""
    return request.app.state.structured_store.list_projects()


@router.get("/projects/{project_id}", response_model=Project)
async def get_project(project_id: str, request: Request) -> Project:
    """Retrieve a single project by ID."""
    project = request.app.state.structured_store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.put("/projects/{project_id}", response_model=Project)
async def update_project(
    project_id: str, body: UpdateProjectRequest, request: Request
) -> Project:
    """Update one or more fields on an existing project."""
    updates = body.model_dump(exclude_none=True)
    if not updates:
        project = request.app.state.structured_store.get_project(project_id)
        if project is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
        return project

    updated = request.app.state.structured_store.update_project(project_id, **updates)
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return updated


@router.post("/projects/{project_id}/scan")
async def scan_project(project_id: str, request: Request) -> dict:
    """Enqueue a codebase scan for the given project (stub)."""
    project = request.app.state.structured_store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return {"status": "scan queued"}
