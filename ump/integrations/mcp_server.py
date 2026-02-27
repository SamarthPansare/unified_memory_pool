from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

from ump.core.memory_store import MemoryStore
from ump.core.models import Decision, MemoryEntry, UserPreference
from ump.core.structured_store import StructuredStore
from ump.integrations.context_builder import ContextBuilder

_data_dir = os.environ.get("UMP_DATA_DIR", os.path.expanduser("~/.ump/data"))
os.makedirs(_data_dir, exist_ok=True)

_memory_store = MemoryStore(persist_dir=os.path.join(_data_dir, "chroma"))
_structured_store = StructuredStore(db_path=os.path.join(_data_dir, "structured.db"))
_context_builder = ContextBuilder(_memory_store, _structured_store)

mcp = FastMCP(
    "Unified Memory Pool",
    instructions=(
        "UMP provides shared memory across AI coding assistants. "
        "Use ump_search to find relevant context before starting tasks. "
        "Use ump_add_memory to store decisions, patterns, and insights for future sessions. "
        "Use ump_get_project to understand the current project's stack and conventions."
    ),
)


@mcp.tool()
def ump_search(query: str, project_id: str | None = None, top_k: int = 10) -> str:
    """Search shared memory by natural language query. Returns relevant context
    from previous sessions across all connected AI tools."""
    results = _memory_store.search(query=query, project_id=project_id, top_k=top_k)
    if not results:
        return "No matching memories found."
    lines = []
    for entry in results:
        tags = ", ".join(entry.tags) if entry.tags else ""
        header = f"[{entry.entry_type}]"
        if tags:
            header += f" ({tags})"
        lines.append(f"{header}\n{entry.content}\n")
    return "\n---\n".join(lines)


@mcp.tool()
def ump_add_memory(
    content: str,
    entry_type: str = "note",
    project_id: str | None = None,
    tags: str = "",
    source: str = "mcp",
) -> str:
    """Store a new memory entry (decision, snippet, note, convention, error_resolution)
    into the shared memory pool for retrieval across AI tools."""
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
    entry = MemoryEntry(
        content=content,
        entry_type=entry_type,
        project_id=project_id,
        tags=tag_list,
        source=source,
    )
    _memory_store.add(entry)
    return f"Memory stored (id={entry.id}, type={entry.entry_type})"


@mcp.tool()
def ump_get_project(project_id: str) -> str:
    """Get project context including stack, conventions, and recent decisions."""
    project = _structured_store.get_project(project_id)
    if not project:
        return f"Project {project_id} not found."
    context = _context_builder.build_context(project_id)
    return context if context else f"Project '{project.name}' exists but has no stored context yet."


@mcp.tool()
def ump_add_decision(
    title: str,
    rationale: str,
    project_id: str,
    alternatives: str = "",
) -> str:
    """Record an architectural or design decision with rationale."""
    alt_list = [a.strip() for a in alternatives.split(",") if a.strip()] if alternatives else []
    decision = Decision(
        project_id=project_id,
        title=title,
        rationale=rationale,
        alternatives_considered=alt_list,
    )
    _structured_store.create_decision(decision)
    _memory_store.add(MemoryEntry(
        content=f"Decision: {title}. Rationale: {rationale}",
        entry_type="decision",
        project_id=project_id,
        source="mcp",
        tags=["decision"],
        metadata={"decision_id": decision.id},
    ))
    return f"Decision recorded: {title} (id={decision.id})"


@mcp.tool()
def ump_get_preferences(project_id: str | None = None) -> str:
    """Retrieve stored user preferences (global and project-scoped)."""
    prefs = _structured_store.list_preferences(project_id)
    global_prefs = _structured_store.list_preferences() if project_id else []
    all_prefs = {p.key: p for p in global_prefs}
    all_prefs.update({p.key: p for p in prefs})
    if not all_prefs:
        return "No preferences stored."
    lines = [f"- {p.key}: {p.value} (scope={p.scope})" for p in all_prefs.values()]
    return "\n".join(lines)


@mcp.tool()
def ump_set_preference(
    key: str,
    value: str,
    scope: str = "global",
    project_id: str | None = None,
) -> str:
    """Set a user preference (e.g., coding style, verbosity level)."""
    pref = UserPreference(key=key, value=value, scope=scope, project_id=project_id)
    _structured_store.set_preference(pref)
    return f"Preference set: {key}={value} (scope={scope})"


@mcp.tool()
def ump_recent_context(project_id: str | None = None, limit: int = 10) -> str:
    """Get recent memory entries for continuity with previous sessions."""
    entries = _memory_store.list_recent(project_id=project_id, limit=limit)
    if not entries:
        return "No recent memories."
    lines = []
    for entry in entries:
        ts = entry.created_at.strftime("%Y-%m-%d %H:%M")
        lines.append(f"[{ts}] [{entry.entry_type}] {entry.content[:200]}")
    return "\n".join(lines)


@mcp.resource("ump://project/{project_id}")
def project_resource(project_id: str) -> str:
    """Full project context including conventions, decisions, and recent activity."""
    context = _context_builder.build_context(project_id)
    return context if context else "No context available for this project."


@mcp.resource("ump://recent")
def recent_resource() -> str:
    """Recent memory entries across all projects."""
    entries = _memory_store.list_recent(limit=20)
    if not entries:
        return "No memories stored yet."
    lines = []
    for entry in entries:
        ts = entry.created_at.strftime("%Y-%m-%d %H:%M")
        lines.append(f"[{ts}] [{entry.entry_type}] {entry.content[:200]}")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
