from __future__ import annotations

from ump.core.memory_store import MemoryStore
from ump.core.models import Decision, MemoryEntry
from ump.core.structured_store import StructuredStore


class DecisionRecorder:
    def __init__(self, memory_store: MemoryStore, structured_store: StructuredStore) -> None:
        self._memory = memory_store
        self._structured = structured_store

    def record(
        self,
        title: str,
        rationale: str,
        project_id: str,
        alternatives: list[str] | None = None,
        context: str | None = None,
    ) -> Decision:
        decision = Decision(
            project_id=project_id,
            title=title,
            rationale=rationale,
            alternatives_considered=alternatives or [],
        )

        self._structured.create_decision(decision)

        content_parts = [f"Decision: {title}", f"Rationale: {rationale}"]
        if alternatives:
            content_parts.append(f"Alternatives considered: {', '.join(alternatives)}.")
        if context:
            content_parts.append(f"Context: {context}")

        self._memory.add(MemoryEntry(
            content=" ".join(content_parts),
            entry_type="decision",
            project_id=project_id,
            source="decision_recorder",
            tags=["decision"],
            metadata={"decision_id": decision.id},
        ))

        return decision
