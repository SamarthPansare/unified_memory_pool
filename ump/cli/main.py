from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from ump.core.memory_store import MemoryStore
from ump.core.models import MemoryEntry, UserPreference
from ump.core.structured_store import StructuredStore
from ump.ingestion.codebase import CodebaseScanner
from ump.integrations.context_builder import ContextBuilder

app = typer.Typer(name="ump", help="Unified Memory Pool — developer memory CLI.", add_completion=False)
project_app = typer.Typer(help="Project management commands.")
prefs_app = typer.Typer(help="User preference commands.")
app.add_typer(project_app, name="project")
app.add_typer(prefs_app, name="prefs")

console = Console()

_ENTRY_TYPES = [
    "decision",
    "snippet",
    "note",
    "convention",
    "error_resolution",
    "preference",
    "conversation_summary",
]


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _get_stores() -> tuple[MemoryStore, StructuredStore]:
    data_dir = os.environ.get("UMP_DATA_DIR", str(Path.home() / ".ump" / "data"))
    os.makedirs(data_dir, exist_ok=True)
    memory_store = MemoryStore(persist_dir=os.path.join(data_dir, "chroma"))
    structured_store = StructuredStore(db_path=os.path.join(data_dir, "structured.db"))
    return memory_store, structured_store


def _find_project_by_cwd(store: StructuredStore):
    cwd = str(Path.cwd())
    for project in store.list_projects():
        if project.path == cwd or cwd.startswith(project.path.rstrip("/") + "/"):
            return project
    return None


# ---------------------------------------------------------------------------
# ump init
# ---------------------------------------------------------------------------


@app.command()
def init(
    name: Optional[str] = typer.Option(None, "--name", "-n", help="Project name (defaults to directory name)."),
) -> None:
    """Register the current directory as a UMP project and run an initial scan."""
    cwd = str(Path.cwd())
    project_name = name or Path(cwd).name

    memory_store, structured_store = _get_stores()

    existing = _find_project_by_cwd(structured_store)
    if existing:
        console.print(
            Panel(
                f"[yellow]Project already registered:[/yellow] [bold]{existing.name}[/bold] (id: {existing.id})",
                title="Already Initialised",
                border_style="yellow",
            )
        )
        raise typer.Exit()

    scanner = CodebaseScanner(memory_store=memory_store, structured_store=structured_store)

    with console.status("[bold green]Detecting stack…"):
        languages = scanner._detect_languages(cwd)
        frameworks = scanner._detect_frameworks(cwd)
        description = scanner._read_readme(cwd)

    from ump.core.models import Project

    project = Project(
        name=project_name,
        path=cwd,
        description=description,
        languages=languages,
        frameworks=frameworks,
    )
    structured_store.create_project(project)

    with console.status("[bold green]Scanning codebase…"):
        results = scanner.scan(project_path=cwd, project_id=project.id)

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold cyan")
    grid.add_column()
    grid.add_row("Project", project.name)
    grid.add_row("ID", project.id)
    grid.add_row("Path", cwd)
    grid.add_row("Languages", ", ".join(results["languages"]) or "—")
    grid.add_row("Frameworks", ", ".join(results["frameworks"]) or "—")
    grid.add_row("Dependencies found", str(results["dependencies_count"]))
    grid.add_row("Memory entries created", str(results["memories_created"]))

    console.print(Panel(grid, title="[bold green]Project Initialised[/bold green]", border_style="green"))


# ---------------------------------------------------------------------------
# ump scan
# ---------------------------------------------------------------------------


@app.command()
def scan() -> None:
    """Rescan the current project's codebase and refresh its memory entries."""
    memory_store, structured_store = _get_stores()
    project = _find_project_by_cwd(structured_store)

    if project is None:
        console.print("[red]No UMP project found for the current directory. Run [bold]ump init[/bold] first.[/red]")
        raise typer.Exit(code=1)

    scanner = CodebaseScanner(memory_store=memory_store, structured_store=structured_store)

    with console.status(f"[bold green]Scanning {project.name}…"):
        results = scanner.scan(project_path=project.path, project_id=project.id)

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold cyan")
    grid.add_column()
    grid.add_row("Project", project.name)
    grid.add_row("Languages", ", ".join(results["languages"]) or "—")
    grid.add_row("Frameworks", ", ".join(results["frameworks"]) or "—")
    grid.add_row("Dependencies found", str(results["dependencies_count"]))
    grid.add_row("Memory entries created", str(results["memories_created"]))

    console.print(Panel(grid, title="[bold green]Scan Complete[/bold green]", border_style="green"))


# ---------------------------------------------------------------------------
# ump search
# ---------------------------------------------------------------------------


@app.command()
def search(
    query: str = typer.Argument(..., help="Natural-language search query."),
    project_id: Optional[str] = typer.Option(None, "--project-id", "-p", help="Restrict search to a project."),
    top_k: int = typer.Option(10, "--top-k", "-k", help="Number of results to return."),
) -> None:
    """Perform semantic search over stored memory entries."""
    memory_store, structured_store = _get_stores()

    if project_id is None:
        project = _find_project_by_cwd(structured_store)
        if project:
            project_id = project.id

    with console.status("[bold green]Searching…"):
        results = memory_store.search(query=query, project_id=project_id, top_k=top_k)

    if not results:
        console.print("[yellow]No results found.[/yellow]")
        raise typer.Exit()

    table = Table(title=f"Search results for: [bold]{query}[/bold]", show_lines=True)
    table.add_column("Type", style="cyan", no_wrap=True)
    table.add_column("Content", overflow="fold")
    table.add_column("Tags", style="dim")
    table.add_column("Source", style="dim")
    table.add_column("Created", style="dim", no_wrap=True)

    for entry in results:
        table.add_row(
            entry.entry_type,
            entry.content[:300],
            ", ".join(entry.tags) or "—",
            entry.source or "—",
            entry.created_at.strftime("%Y-%m-%d"),
        )

    console.print(table)


# ---------------------------------------------------------------------------
# ump add
# ---------------------------------------------------------------------------


@app.command()
def add(
    content: str = typer.Argument(..., help="Memory entry content."),
    entry_type: str = typer.Option(..., "--type", "-t", help=f"Entry type: {', '.join(_ENTRY_TYPES)}"),
    project_id: Optional[str] = typer.Option(None, "--project-id", "-p", help="Associate with a project."),
    tags: Optional[str] = typer.Option(None, "--tags", help="Comma-separated tags."),
    source: Optional[str] = typer.Option(None, "--source", help="Source label for this entry."),
) -> None:
    """Add a new memory entry to the store."""
    if entry_type not in _ENTRY_TYPES:
        console.print(f"[red]Invalid type [bold]{entry_type}[/bold]. Choose from: {', '.join(_ENTRY_TYPES)}[/red]")
        raise typer.Exit(code=1)

    memory_store, structured_store = _get_stores()

    if project_id is None:
        project = _find_project_by_cwd(structured_store)
        if project:
            project_id = project.id

    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []

    entry = MemoryEntry(
        content=content,
        entry_type=entry_type,  # type: ignore[arg-type]
        project_id=project_id,
        tags=tag_list,
        source=source,
    )

    with console.status("[bold green]Storing entry…"):
        memory_store.add(entry)

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold cyan")
    grid.add_column()
    grid.add_row("ID", entry.id)
    grid.add_row("Type", entry.entry_type)
    grid.add_row("Project", project_id or "—")
    grid.add_row("Tags", ", ".join(tag_list) or "—")
    grid.add_row("Content", content[:120] + ("…" if len(content) > 120 else ""))

    console.print(Panel(grid, title="[bold green]Entry Added[/bold green]", border_style="green"))


# ---------------------------------------------------------------------------
# ump list
# ---------------------------------------------------------------------------


@app.command(name="list")
def list_entries(
    recent: int = typer.Option(20, "--recent", "-n", help="Number of most recent entries to show."),
    project_id: Optional[str] = typer.Option(None, "--project-id", "-p", help="Filter by project."),
) -> None:
    """List recent memory entries."""
    memory_store, structured_store = _get_stores()

    if project_id is None:
        project = _find_project_by_cwd(structured_store)
        if project:
            project_id = project.id

    with console.status("[bold green]Fetching entries…"):
        entries = memory_store.list_recent(project_id=project_id, limit=recent)

    if not entries:
        console.print("[yellow]No entries found.[/yellow]")
        raise typer.Exit()

    table = Table(title="Recent Memory Entries", show_lines=True)
    table.add_column("Type", style="cyan", no_wrap=True)
    table.add_column("Content", overflow="fold")
    table.add_column("Tags", style="dim")
    table.add_column("Source", style="dim")
    table.add_column("Created", style="dim", no_wrap=True)

    for entry in entries:
        table.add_row(
            entry.entry_type,
            entry.content[:250],
            ", ".join(entry.tags) or "—",
            entry.source or "—",
            entry.created_at.strftime("%Y-%m-%d %H:%M"),
        )

    console.print(table)


# ---------------------------------------------------------------------------
# ump project info
# ---------------------------------------------------------------------------


@project_app.command(name="info")
def project_info() -> None:
    """Show full context for the current project."""
    memory_store, structured_store = _get_stores()
    project = _find_project_by_cwd(structured_store)

    if project is None:
        console.print("[red]No UMP project found for the current directory. Run [bold]ump init[/bold] first.[/red]")
        raise typer.Exit(code=1)

    builder = ContextBuilder(memory_store=memory_store, structured_store=structured_store)

    with console.status("[bold green]Building context…"):
        context = builder.build_context(project_id=project.id)

    if not context:
        console.print(Panel("[dim]No context available for this project yet.[/dim]", title=project.name))
        raise typer.Exit()

    console.print(Panel(context, title=f"[bold]{project.name}[/bold] — Context", border_style="blue"))


# ---------------------------------------------------------------------------
# ump prefs set / get
# ---------------------------------------------------------------------------


@prefs_app.command(name="set")
def prefs_set(
    key: str = typer.Argument(..., help="Preference key."),
    value: str = typer.Argument(..., help="Preference value."),
    scope: str = typer.Option("global", "--scope", "-s", help="Scope: global or project."),
    project_id: Optional[str] = typer.Option(None, "--project-id", "-p", help="Project scope ID."),
) -> None:
    """Set a user preference."""
    if scope not in ("global", "project"):
        console.print("[red]Scope must be [bold]global[/bold] or [bold]project[/bold].[/red]")
        raise typer.Exit(code=1)

    _, structured_store = _get_stores()

    if scope == "project" and project_id is None:
        project = _find_project_by_cwd(structured_store)
        if project:
            project_id = project.id
        else:
            console.print("[red]Project scope requires a project. Use --project-id or run from a project directory.[/red]")
            raise typer.Exit(code=1)

    pref = UserPreference(
        key=key,
        value=value,
        scope=scope,  # type: ignore[arg-type]
        project_id=project_id if scope == "project" else None,
    )

    structured_store.set_preference(pref)

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold cyan")
    grid.add_column()
    grid.add_row("Key", key)
    grid.add_row("Value", value)
    grid.add_row("Scope", scope)
    if project_id and scope == "project":
        grid.add_row("Project", project_id)

    console.print(Panel(grid, title="[bold green]Preference Set[/bold green]", border_style="green"))


@prefs_app.command(name="get")
def prefs_get(
    key: str = typer.Argument(..., help="Preference key."),
    project_id: Optional[str] = typer.Option(None, "--project-id", "-p", help="Look up in project scope."),
) -> None:
    """Get a user preference value."""
    _, structured_store = _get_stores()

    if project_id is None:
        project = _find_project_by_cwd(structured_store)
        if project:
            project_id = project.id

    pref = structured_store.get_preference(key=key, project_id=project_id)
    if pref is None and project_id is not None:
        pref = structured_store.get_preference(key=key, project_id=None)

    if pref is None:
        console.print(f"[yellow]Preference [bold]{key}[/bold] not found.[/yellow]")
        raise typer.Exit(code=1)

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="bold cyan")
    grid.add_column()
    grid.add_row("Key", pref.key)
    grid.add_row("Value", pref.value)
    grid.add_row("Scope", pref.scope)
    if pref.project_id:
        grid.add_row("Project", pref.project_id)

    console.print(Panel(grid, title="[bold]Preference[/bold]", border_style="blue"))


# ---------------------------------------------------------------------------
# ump serve
# ---------------------------------------------------------------------------


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind host."),
    port: int = typer.Option(8420, "--port", help="Bind port."),
) -> None:
    """Start the UMP API server."""
    try:
        import uvicorn
    except ImportError:
        console.print("[red]uvicorn is not installed. Install it with: pip install uvicorn[/red]")
        raise typer.Exit(code=1)

    from ump.api.server import create_app

    console.print(
        Panel(
            f"[bold green]Starting UMP API server[/bold green] on [bold]{host}:{port}[/bold]",
            border_style="green",
        )
    )
    uvicorn.run(create_app(), host=host, port=port)


# ---------------------------------------------------------------------------
# ump export
# ---------------------------------------------------------------------------


@app.command()
def export(
    project_id: Optional[str] = typer.Option(None, "--project-id", "-p", help="Export entries for a specific project."),
) -> None:
    """Export all memory entries as a JSON array to stdout."""
    memory_store, structured_store = _get_stores()

    if project_id is None:
        project = _find_project_by_cwd(structured_store)
        if project:
            project_id = project.id

    entries = memory_store.list_recent(project_id=project_id, limit=10_000)
    payload = [
        {
            "id": e.id,
            "content": e.content,
            "entry_type": e.entry_type,
            "project_id": e.project_id,
            "tags": e.tags,
            "source": e.source,
            "metadata": e.metadata,
            "created_at": e.created_at.isoformat(),
            "updated_at": e.updated_at.isoformat(),
        }
        for e in entries
    ]
    sys.stdout.write(json.dumps(payload, indent=2))
    sys.stdout.write("\n")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------


def main() -> None:
    app()


if __name__ == "__main__":
    main()
