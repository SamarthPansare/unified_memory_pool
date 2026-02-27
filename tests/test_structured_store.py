from __future__ import annotations

import pytest

from ump.core.models import Decision, Project, UserPreference
from ump.core.structured_store import StructuredStore


@pytest.fixture()
def store(tmp_path):
    return StructuredStore(db_path=str(tmp_path / "structured.db"))


def _make_project(**kwargs) -> Project:
    defaults = {
        "name": "Test Project",
        "path": "/workspace/test",
        "description": "A test project",
        "languages": ["python"],
        "frameworks": ["fastapi"],
        "conventions": {"style": "black"},
    }
    defaults.update(kwargs)
    return Project(**defaults)


def _make_decision(project_id: str, **kwargs) -> Decision:
    defaults = {
        "project_id": project_id,
        "title": "Use SQLite for storage",
        "rationale": "Lightweight, no server needed",
        "alternatives_considered": ["PostgreSQL", "MySQL"],
    }
    defaults.update(kwargs)
    return Decision(**defaults)


def _make_preference(key: str, value: str, scope: str = "global", project_id: str | None = None) -> UserPreference:
    return UserPreference(key=key, value=value, scope=scope, project_id=project_id)


# --- Project tests ---


def test_create_and_get_project(store):
    project = _make_project()
    store.create_project(project)

    result = store.get_project(project.id)

    assert result is not None
    assert result.id == project.id
    assert result.name == "Test Project"
    assert result.path == "/workspace/test"
    assert result.description == "A test project"
    assert result.languages == ["python"]
    assert result.frameworks == ["fastapi"]
    assert result.conventions == {"style": "black"}


def test_list_projects(store):
    store.create_project(_make_project(name="Alpha", path="/alpha"))
    store.create_project(_make_project(name="Beta", path="/beta"))

    results = store.list_projects()

    assert len(results) == 2
    names = {r.name for r in results}
    assert names == {"Alpha", "Beta"}


def test_update_project(store):
    project = _make_project(name="Original", languages=["python"])
    store.create_project(project)

    updated = store.update_project(project.id, name="Updated", languages=["python", "typescript"])

    assert updated is not None
    assert updated.name == "Updated"
    assert updated.languages == ["python", "typescript"]


def test_delete_project(store):
    project = _make_project()
    store.create_project(project)

    assert store.get_project(project.id) is not None

    result = store.delete_project(project.id)

    assert result is True
    assert store.get_project(project.id) is None


def test_delete_nonexistent_project(store):
    result = store.delete_project("nonexistent-id")
    assert result is False


# --- Decision tests ---


def test_create_and_get_decision(store):
    project = _make_project()
    store.create_project(project)

    decision = _make_decision(
        project_id=project.id,
        title="Adopt async everywhere",
        rationale="Better throughput under I/O load",
        alternatives_considered=["sync with threads", "multiprocessing"],
    )
    store.create_decision(decision)

    result = store.get_decision(decision.id)

    assert result is not None
    assert result.id == decision.id
    assert result.project_id == project.id
    assert result.title == "Adopt async everywhere"
    assert result.rationale == "Better throughput under I/O load"
    assert result.alternatives_considered == ["sync with threads", "multiprocessing"]


def test_list_decisions_by_project(store):
    proj_a = _make_project(name="A", path="/a")
    proj_b = _make_project(name="B", path="/b")
    store.create_project(proj_a)
    store.create_project(proj_b)

    store.create_decision(_make_decision(project_id=proj_a.id, title="Decision A1"))
    store.create_decision(_make_decision(project_id=proj_a.id, title="Decision A2"))
    store.create_decision(_make_decision(project_id=proj_b.id, title="Decision B1"))

    results = store.list_decisions(project_id=proj_a.id)

    assert len(results) == 2
    assert all(r.project_id == proj_a.id for r in results)
    titles = {r.title for r in results}
    assert titles == {"Decision A1", "Decision A2"}


# --- Preference tests ---


def test_set_and_get_preference(store):
    pref = _make_preference(key="editor.theme", value="dark")
    store.set_preference(pref)

    result = store.get_preference("editor.theme")

    assert result is not None
    assert result.key == "editor.theme"
    assert result.value == "dark"
    assert result.scope == "global"


def test_upsert_preference(store):
    pref_v1 = _make_preference(key="editor.font_size", value="14")
    store.set_preference(pref_v1)

    pref_v2 = _make_preference(key="editor.font_size", value="16")
    store.set_preference(pref_v2)

    result = store.get_preference("editor.font_size")
    all_prefs = store.list_preferences()

    assert result is not None
    assert result.value == "16"
    font_prefs = [p for p in all_prefs if p.key == "editor.font_size"]
    assert len(font_prefs) == 1


def test_delete_preference(store):
    pref = _make_preference(key="editor.rulers", value="80,120")
    store.set_preference(pref)

    assert store.get_preference("editor.rulers") is not None

    result = store.delete_preference("editor.rulers")

    assert result is True
    assert store.get_preference("editor.rulers") is None


def test_list_preferences_by_project(store):
    proj = _make_project()
    store.create_project(proj)

    store.set_preference(_make_preference(key="indent", value="4", scope="project", project_id=proj.id))
    store.set_preference(_make_preference(key="quotes", value="double", scope="project", project_id=proj.id))
    store.set_preference(_make_preference(key="editor.theme", value="light", scope="global"))

    results = store.list_preferences(project_id=proj.id)

    assert len(results) == 2
    keys = {r.key for r in results}
    assert keys == {"indent", "quotes"}
