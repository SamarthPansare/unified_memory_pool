from __future__ import annotations

from ump.core.memory_store import MemoryStore
from ump.core.models import Decision, Project, UserPreference
from ump.core.structured_store import StructuredStore


class ContextBuilder:
    def __init__(self, memory_store: MemoryStore, structured_store: StructuredStore) -> None:
        self._memory = memory_store
        self._structured = structured_store

    def build_context(self, project_id: str, task_description: str = "") -> str:
        sections: list[str] = []

        project = self._structured.get_project(project_id)
        if project:
            sections.append(self._format_project(project))

        decisions = self._structured.list_decisions(project_id)
        if decisions:
            sections.append(self._format_decisions(decisions))

        prefs = self._structured.list_preferences(project_id)
        global_prefs = self._structured.list_preferences()
        all_prefs = {p.key: p for p in global_prefs}
        all_prefs.update({p.key: p for p in prefs})
        if all_prefs:
            sections.append(self._format_preferences(list(all_prefs.values())))

        if task_description:
            relevant = self._memory.search(
                query=task_description,
                project_id=project_id,
                top_k=10,
            )
            if relevant:
                sections.append(self._format_memories(relevant))

        recent = self._memory.list_recent(project_id=project_id, limit=5)
        if recent:
            sections.append(self._format_recent(recent))

        if not sections:
            return ""

        return "\n\n".join(sections)

    def _format_project(self, project: Project) -> str:
        lines = [f"## Project: {project.name}"]
        if project.description:
            lines.append(project.description)
        if project.languages:
            lines.append(f"Languages: {', '.join(project.languages)}")
        if project.frameworks:
            lines.append(f"Frameworks: {', '.join(project.frameworks)}")
        if project.conventions:
            conv_parts = [f"{k}: {v}" for k, v in project.conventions.items()]
            lines.append(f"Conventions: {'; '.join(conv_parts)}")
        return "\n".join(lines)

    def _format_decisions(self, decisions: list[Decision]) -> str:
        lines = ["## Key Decisions"]
        for d in decisions[-10:]:
            lines.append(f"- {d.title}: {d.rationale}")
        return "\n".join(lines)

    def _format_preferences(self, prefs: list[UserPreference]) -> str:
        lines = ["## Preferences"]
        for p in prefs:
            lines.append(f"- {p.key}: {p.value}")
        return "\n".join(lines)

    def _format_memories(self, memories: list) -> str:
        lines = ["## Relevant Context"]
        for m in memories:
            lines.append(f"- [{m.entry_type}] {m.content[:200]}")
        return "\n".join(lines)

    def _format_recent(self, memories: list) -> str:
        lines = ["## Recent Activity"]
        for m in memories:
            lines.append(f"- [{m.entry_type}] {m.content[:150]}")
        return "\n".join(lines)
