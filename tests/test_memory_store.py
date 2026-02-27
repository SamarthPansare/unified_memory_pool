from __future__ import annotations

import hashlib
import time
from unittest.mock import patch

import pytest

from ump.core.memory_store import MemoryStore
from ump.core.models import MemoryEntry


def _mock_embed(text: str) -> list[float]:
    h = hashlib.md5(text.encode()).hexdigest()
    vec = [int(c, 16) / 15.0 for c in h]
    return (vec * 12)[:384]


@pytest.fixture()
def store(tmp_path):
    with patch("ump.core.memory_store.embed", side_effect=_mock_embed):
        yield MemoryStore(persist_dir=str(tmp_path / "chroma"))


def _make_entry(**kwargs) -> MemoryEntry:
    defaults = {"content": "test content", "entry_type": "note"}
    defaults.update(kwargs)
    return MemoryEntry(**defaults)


def test_add_and_get(store):
    entry = _make_entry(
        content="Use black for formatting",
        entry_type="convention",
        project_id="proj-1",
        tags=["python", "style"],
        source="user",
        metadata={"confidence": "high"},
    )
    store.add(entry)

    result = store.get(entry.id)

    assert result is not None
    assert result.id == entry.id
    assert result.content == "Use black for formatting"
    assert result.entry_type == "convention"
    assert result.project_id == "proj-1"
    assert result.tags == ["python", "style"]
    assert result.source == "user"
    assert result.metadata == {"confidence": "high"}


def test_search_returns_relevant(store):
    store.add(_make_entry(content="Python uses indentation for blocks", entry_type="convention"))
    store.add(_make_entry(content="Always write unit tests for new code", entry_type="note"))
    store.add(_make_entry(content="Use snake_case for variable names in Python", entry_type="convention"))

    results = store.search("Python naming conventions")

    assert len(results) > 0
    contents = [r.content for r in results]
    assert any("Python" in c or "snake_case" in c for c in contents[:2])


def test_search_with_project_filter(store):
    store.add(_make_entry(content="Alpha project decision", entry_type="decision", project_id="alpha"))
    store.add(_make_entry(content="Beta project decision", entry_type="decision", project_id="beta"))
    store.add(_make_entry(content="Alpha project note", entry_type="note", project_id="alpha"))

    results = store.search("project decision", project_id="alpha")

    assert len(results) > 0
    assert all(r.project_id == "alpha" for r in results)


def test_update_content(store):
    entry = _make_entry(content="Original content", entry_type="note")
    store.add(entry)

    original_updated_at = store.get(entry.id).updated_at

    time.sleep(0.01)
    updated = store.update(entry.id, content="Updated content")

    assert updated is not None
    assert updated.content == "Updated content"
    assert updated.updated_at > original_updated_at


def test_update_metadata(store):
    entry = _make_entry(content="Some note", entry_type="note", metadata={"key1": "value1"})
    store.add(entry)

    updated = store.update(entry.id, metadata={"key2": "value2"})

    assert updated is not None
    assert updated.metadata["key1"] == "value1"
    assert updated.metadata["key2"] == "value2"


def test_delete(store):
    entry = _make_entry(content="To be deleted", entry_type="note")
    store.add(entry)

    assert store.get(entry.id) is not None

    result = store.delete(entry.id)

    assert result is True
    assert store.get(entry.id) is None


def test_delete_nonexistent(store):
    result = store.delete("00000000-0000-0000-0000-000000000000")
    assert result is False


def test_list_recent(store):
    entries = [
        _make_entry(content=f"Entry {i}", entry_type="note")
        for i in range(5)
    ]
    for entry in entries:
        store.add(entry)
        time.sleep(0.01)

    results = store.list_recent(limit=3)

    assert len(results) == 3
    for i in range(len(results) - 1):
        assert results[i].created_at >= results[i + 1].created_at


def test_count(store):
    assert store.count() == 0

    for i in range(3):
        store.add(_make_entry(content=f"Entry {i}", entry_type="note"))

    assert store.count() == 3
