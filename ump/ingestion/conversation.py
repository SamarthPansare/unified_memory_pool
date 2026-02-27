from __future__ import annotations

import re

from ump.core.memory_store import MemoryStore
from ump.core.models import MemoryEntry

_RE_DECISION = re.compile(
    r"^[^\n]{0,200}?\b(?:decided|chose|will use|going with|we(?:'re| are) using|picked|selected)\b[^\n]+",
    re.IGNORECASE | re.MULTILINE,
)

_RE_TODO = re.compile(
    r"^[^\n]{0,200}?\b(?:TODO|FIXME|need to|should|we need to|must)\b[^\n]+",
    re.IGNORECASE | re.MULTILINE,
)

_RE_ERROR_RESOLUTION = re.compile(
    r"^[^\n]{0,200}?\b(?:fixed|resolved|solution(?:\s+(?:was|is))?|the (?:issue|problem|bug) was|turns out|it was)\b[^\n]+",
    re.IGNORECASE | re.MULTILINE,
)

_RE_CODE_BLOCK = re.compile(r"```(?:\w+)?\n(.*?)```", re.DOTALL)


class ConversationSummarizer:
    def __init__(self, memory_store: MemoryStore) -> None:
        self._memory = memory_store

    def summarize(
        self,
        text: str,
        project_id: str | None = None,
        source: str = "manual",
    ) -> list[MemoryEntry]:
        created: list[MemoryEntry] = []

        for decision in self._extract_decisions(text):
            entry = MemoryEntry(
                content=decision,
                entry_type="decision",
                project_id=project_id,
                source=source,
                tags=["conversation", "decision"],
            )
            self._memory.add(entry)
            created.append(entry)

        for todo in self._extract_todos(text):
            entry = MemoryEntry(
                content=todo,
                entry_type="note",
                project_id=project_id,
                source=source,
                tags=["conversation", "todo"],
            )
            self._memory.add(entry)
            created.append(entry)

        for resolution in self._extract_error_resolutions(text):
            entry = MemoryEntry(
                content=resolution,
                entry_type="error_resolution",
                project_id=project_id,
                source=source,
                tags=["conversation", "fix"],
            )
            self._memory.add(entry)
            created.append(entry)

        for block in self._extract_code_blocks(text):
            entry = MemoryEntry(
                content=block,
                entry_type="snippet",
                project_id=project_id,
                source=source,
                tags=["conversation", "code"],
            )
            self._memory.add(entry)
            created.append(entry)

        return created

    def _extract_decisions(self, text: str) -> list[str]:
        return _unique_stripped([m.group() for m in _RE_DECISION.finditer(text)])

    def _extract_todos(self, text: str) -> list[str]:
        return _unique_stripped([m.group() for m in _RE_TODO.finditer(text)])

    def _extract_error_resolutions(self, text: str) -> list[str]:
        return _unique_stripped([m.group() for m in _RE_ERROR_RESOLUTION.finditer(text)])

    def _extract_code_blocks(self, text: str) -> list[str]:
        return [block.strip() for block in _RE_CODE_BLOCK.findall(text) if block.strip()]


def _unique_stripped(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        stripped = item.strip()
        if stripped and stripped not in seen:
            seen.add(stripped)
            result.append(stripped)
    return result
