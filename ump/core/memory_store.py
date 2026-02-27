from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import chromadb

from ump.core.embeddings import embed
from ump.core.models import MemoryEntry

_COLLECTION_NAME = "ump_memories"
_TAG_SEPARATOR = ","


class MemoryStore:
    """Persistent vector store for MemoryEntry objects backed by ChromaDB.

    All embeddings are produced by the shared SentenceTransformer model in
    ump.core.embeddings so the embedding model is loaded only once per process.

    Args:
        persist_dir (str): Directory path where ChromaDB will persist data.
    """

    def __init__(self, persist_dir: str) -> None:
        self._client = chromadb.PersistentClient(path=persist_dir)
        self._col = self._client.get_or_create_collection(
            name=_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    # ------------------------------------------------------------------
    # Public CRUD
    # ------------------------------------------------------------------

    def add(self, entry: MemoryEntry) -> MemoryEntry:
        """Embed entry content and persist it to ChromaDB.

        Args:
            entry (MemoryEntry): The memory entry to store.

        Returns:
            MemoryEntry: The same entry, unchanged.
        """
        embedding = embed(entry.content)
        self._col.add(
            ids=[entry.id],
            embeddings=[embedding],
            documents=[entry.content],
            metadatas=[_entry_to_metadata(entry)],
        )
        return entry

    def search(
        self,
        query: str,
        project_id: str | None = None,
        entry_type: str | None = None,
        top_k: int = 10,
    ) -> list[MemoryEntry]:
        """Semantic search over stored memories.

        Args:
            query (str): Natural-language query string.
            project_id (str | None): Restrict results to this project.
            entry_type (str | None): Restrict results to this entry type.
            top_k (int): Maximum number of results to return.

        Returns:
            list[MemoryEntry]: Matching entries ordered by relevance.
        """
        total = self._col.count()
        if total == 0:
            return []

        where = _build_where(project_id=project_id, entry_type=entry_type)
        kwargs: dict[str, Any] = {
            "query_embeddings": [embed(query)],
            "n_results": min(top_k, total),
            "include": ["documents", "metadatas"],
        }
        if where:
            kwargs["where"] = where

        results = self._col.query(**kwargs)
        return _unpack_query_results(results)

    def get(self, memory_id: str) -> MemoryEntry | None:
        """Retrieve a single entry by its ID.

        Args:
            memory_id (str): The UUID of the memory entry.

        Returns:
            MemoryEntry | None: The entry, or None if not found.
        """
        result = self._col.get(
            ids=[memory_id],
            include=["documents", "metadatas"],
        )
        ids = result.get("ids") or []
        if not ids:
            return None
        return _metadata_to_entry(
            doc=result["documents"][0],
            metadata=result["metadatas"][0],
            entry_id=ids[0],
        )

    def update(
        self,
        memory_id: str,
        content: str | None = None,
        metadata: dict | None = None,
        tags: list[str] | None = None,
    ) -> MemoryEntry | None:
        """Update fields on an existing entry.

        Re-embeds content when content changes. Any combination of content,
        metadata, and tags can be updated independently.

        Args:
            memory_id (str): The UUID of the entry to update.
            content (str | None): Replacement content, or None to keep existing.
            metadata (dict | None): Metadata dict to merge into existing metadata.
            tags (list[str] | None): Replacement tag list, or None to keep existing.

        Returns:
            MemoryEntry | None: The updated entry, or None if not found.
        """
        existing = self.get(memory_id)
        if existing is None:
            return None

        updated = existing.model_copy(
            update={
                "content": content if content is not None else existing.content,
                "tags": tags if tags is not None else existing.tags,
                "metadata": {**existing.metadata, **(metadata or {})},
                "updated_at": datetime.now(timezone.utc),
            }
        )

        update_kwargs: dict[str, Any] = {
            "ids": [memory_id],
            "documents": [updated.content],
            "metadatas": [_entry_to_metadata(updated)],
        }
        if content is not None:
            update_kwargs["embeddings"] = [embed(updated.content)]

        self._col.update(**update_kwargs)
        return updated

    def delete(self, memory_id: str) -> bool:
        """Delete an entry by ID.

        Args:
            memory_id (str): The UUID of the entry to delete.

        Returns:
            bool: True if the entry existed and was deleted, False otherwise.
        """
        result = self._col.get(ids=[memory_id], include=[])
        if not (result.get("ids") or []):
            return False
        self._col.delete(ids=[memory_id])
        return True

    def list_recent(
        self,
        project_id: str | None = None,
        limit: int = 20,
    ) -> list[MemoryEntry]:
        """Return recent entries sorted by created_at descending.

        ChromaDB does not support server-side ordering, so results are
        fetched (optionally filtered by project) and sorted in Python.

        Args:
            project_id (str | None): Restrict to this project, or None for all.
            limit (int): Maximum number of entries to return.

        Returns:
            list[MemoryEntry]: Most recently created entries, newest first.
        """
        kwargs: dict[str, Any] = {"include": ["documents", "metadatas"]}
        if project_id is not None:
            kwargs["where"] = {"project_id": project_id}

        result = self._col.get(**kwargs)
        ids: list[str] = result.get("ids") or []
        docs: list[str] = result.get("documents") or []
        metas: list[dict] = result.get("metadatas") or []

        entries = [
            _metadata_to_entry(doc=doc, metadata=meta, entry_id=eid)
            for eid, doc, meta in zip(ids, docs, metas)
        ]
        entries.sort(key=lambda e: e.created_at, reverse=True)
        return entries[:limit]

    def count(self) -> int:
        """Return the total number of entries in the collection.

        Returns:
            int: Entry count.
        """
        return self._col.count()


# ------------------------------------------------------------------
# Private helpers (module-level so they are reusable without an instance)
# ------------------------------------------------------------------

def _entry_to_metadata(entry: MemoryEntry) -> dict[str, str | int | float | bool]:
    """Flatten a MemoryEntry into a ChromaDB-compatible metadata dict.

    ChromaDB only accepts str, int, float, and bool values. Nested
    structures from entry.metadata are JSON-encoded as strings. Optional
    fields that are None are omitted entirely to avoid ChromaDB rejecting
    None values.

    Args:
        entry (MemoryEntry): Source entry.

    Returns:
        dict: Flat metadata dict safe for ChromaDB storage.
    """
    meta: dict[str, str | int | float | bool] = {
        "entry_type": entry.entry_type,
        "tags": _TAG_SEPARATOR.join(entry.tags),
        "created_at": entry.created_at.isoformat(),
        "updated_at": entry.updated_at.isoformat(),
    }
    if entry.project_id is not None:
        meta["project_id"] = entry.project_id
    if entry.source is not None:
        meta["source"] = entry.source

    for key, value in entry.metadata.items():
        chroma_key = f"meta__{key}"
        if isinstance(value, (str, int, float, bool)):
            meta[chroma_key] = value
        else:
            meta[chroma_key] = json.dumps(value)

    return meta


def _metadata_to_entry(doc: str, metadata: dict, entry_id: str) -> MemoryEntry:
    """Reconstruct a MemoryEntry from a ChromaDB document and its metadata.

    Args:
        doc (str): The stored document text (the original content).
        metadata (dict): The flat metadata dict returned by ChromaDB.
        entry_id (str): The ChromaDB document ID.

    Returns:
        MemoryEntry: Fully reconstructed entry.
    """
    raw_tags: str = metadata.get("tags", "")
    tags = [t for t in raw_tags.split(_TAG_SEPARATOR) if t] if raw_tags else []

    _RESERVED = {"entry_type", "tags", "created_at", "updated_at", "project_id", "source"}
    extra_meta: dict[str, Any] = {}
    for key, value in metadata.items():
        if key in _RESERVED or not key.startswith("meta__"):
            continue
        field = key[len("meta__"):]
        if isinstance(value, str):
            try:
                extra_meta[field] = json.loads(value)
            except (json.JSONDecodeError, ValueError):
                extra_meta[field] = value
        else:
            extra_meta[field] = value

    return MemoryEntry(
        id=entry_id,
        content=doc,
        entry_type=metadata["entry_type"],
        project_id=metadata.get("project_id") or None,
        source=metadata.get("source") or None,
        tags=tags,
        metadata=extra_meta,
        created_at=datetime.fromisoformat(metadata["created_at"]),
        updated_at=datetime.fromisoformat(metadata["updated_at"]),
    )


def _build_where(
    project_id: str | None,
    entry_type: str | None,
) -> dict | None:
    """Build a ChromaDB where-clause from optional filter values.

    Args:
        project_id (str | None): Filter by project_id field.
        entry_type (str | None): Filter by entry_type field.

    Returns:
        dict | None: A ChromaDB where dict, or None if no filters apply.
    """
    conditions: list[dict] = []
    if project_id is not None:
        conditions.append({"project_id": project_id})
    if entry_type is not None:
        conditions.append({"entry_type": entry_type})

    if not conditions:
        return None
    if len(conditions) == 1:
        return conditions[0]
    return {"$and": conditions}


def _unpack_query_results(results: dict) -> list[MemoryEntry]:
    """Convert a raw ChromaDB query result into a flat list of MemoryEntry objects.

    ChromaDB wraps results in an outer list (one element per query embedding).
    This function flattens that outer dimension since MemoryStore always issues
    single-query calls.

    Args:
        results (dict): Raw return value from collection.query().

    Returns:
        list[MemoryEntry]: Reconstructed entries in relevance order.
    """
    ids_outer: list[list[str]] = results.get("ids") or []
    docs_outer: list[list[str]] = results.get("documents") or []
    metas_outer: list[list[dict]] = results.get("metadatas") or []

    entries: list[MemoryEntry] = []
    for ids, docs, metas in zip(ids_outer, docs_outer, metas_outer):
        for eid, doc, meta in zip(ids, docs, metas):
            entries.append(_metadata_to_entry(doc=doc, metadata=meta, entry_id=eid))
    return entries
