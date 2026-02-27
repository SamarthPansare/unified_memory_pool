from __future__ import annotations

import hashlib
import os
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient


def _mock_embed(text: str) -> list[float]:
    h = hashlib.md5(text.encode()).hexdigest()
    vec = [int(c, 16) / 15.0 for c in h]
    return (vec * 12)[:384]


@pytest.fixture()
def client(tmp_path):
    os.environ["UMP_DATA_DIR"] = str(tmp_path / "ump_data")
    with patch("ump.core.memory_store.embed", side_effect=_mock_embed):
        from ump.api.server import create_app
        app = create_app()
        with TestClient(app) as c:
            yield c


# --- Health ---


def test_health(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "memory_count" in data


# --- Memory ---


def test_create_and_get_memory(client):
    payload = {
        "content": "Always use type hints in Python",
        "entry_type": "convention",
        "project_id": "proj-abc",
        "tags": ["python", "typing"],
        "source": "user",
        "metadata": {"priority": "high"},
    }

    create_response = client.post("/api/memory", json=payload)
    assert create_response.status_code == 201
    created = create_response.json()
    assert created["content"] == payload["content"]
    assert created["entry_type"] == "convention"
    assert created["project_id"] == "proj-abc"
    assert created["tags"] == ["python", "typing"]

    memory_id = created["id"]
    get_response = client.get(f"/api/memory/{memory_id}")
    assert get_response.status_code == 200
    fetched = get_response.json()
    assert fetched["id"] == memory_id
    assert fetched["content"] == payload["content"]


def test_search_memory(client):
    client.post("/api/memory", json={
        "content": "Use pytest for all Python tests",
        "entry_type": "convention",
    })
    client.post("/api/memory", json={
        "content": "Deploy using Docker containers",
        "entry_type": "decision",
    })

    response = client.post("/api/memory/search", json={"query": "Python testing framework", "top_k": 5})

    assert response.status_code == 200
    results = response.json()
    assert isinstance(results, list)
    assert len(results) >= 1


def test_update_memory(client):
    create_response = client.post("/api/memory", json={
        "content": "Original note content",
        "entry_type": "note",
        "tags": ["old"],
    })
    assert create_response.status_code == 201
    memory_id = create_response.json()["id"]

    update_response = client.put(f"/api/memory/{memory_id}", json={
        "content": "Updated note content",
        "tags": ["new", "updated"],
    })
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["content"] == "Updated note content"
    assert updated["tags"] == ["new", "updated"]

    get_response = client.get(f"/api/memory/{memory_id}")
    assert get_response.status_code == 200
    assert get_response.json()["content"] == "Updated note content"


def test_delete_memory(client):
    create_response = client.post("/api/memory", json={
        "content": "Temporary note",
        "entry_type": "note",
    })
    assert create_response.status_code == 201
    memory_id = create_response.json()["id"]

    delete_response = client.delete(f"/api/memory/{memory_id}")
    assert delete_response.status_code == 204

    get_response = client.get(f"/api/memory/{memory_id}")
    assert get_response.status_code == 404


# --- Projects ---


def test_create_and_list_projects(client):
    payload = {
        "name": "My API Service",
        "path": "/workspace/api-service",
        "description": "A FastAPI microservice",
        "languages": ["python"],
        "frameworks": ["fastapi", "sqlalchemy"],
        "conventions": {"line_length": 100},
    }

    create_response = client.post("/api/projects", json=payload)
    assert create_response.status_code == 201
    created = create_response.json()
    assert created["name"] == "My API Service"
    assert created["languages"] == ["python"]
    assert "id" in created

    list_response = client.get("/api/projects")
    assert list_response.status_code == 200
    projects = list_response.json()
    assert len(projects) >= 1
    assert any(p["id"] == created["id"] for p in projects)


def test_get_project_not_found(client):
    response = client.get("/api/projects/nonexistent-project-id")
    assert response.status_code == 404


def test_recent_memory(client):
    for i in range(3):
        client.post("/api/memory", json={
            "content": f"Note number {i}",
            "entry_type": "note",
        })

    response = client.get("/api/memory/recent?limit=2")

    assert response.status_code == 200
    results = response.json()
    assert len(results) == 2
