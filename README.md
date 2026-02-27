# Unified Memory Pool (UMP)

Shared memory system for multi-agent AI development. Store decisions, patterns, and context once — access from Claude Code, Cursor, or any MCP-compatible tool.

## Quick Start

```bash
pip install -e .

# Initialize a project
cd /path/to/your/project
ump init

# Search memory
ump search "authentication approach"

# Add a decision
ump add --type decision "Using JWT for auth because the API is stateless"

# View project context
ump project info

# Start the API server
ump serve
```

## MCP Setup

### Claude Code

Add to `~/.claude/settings.json`:

```json
{
  "mcpServers": {
    "ump": {
      "command": "python",
      "args": ["-m", "ump.integrations.mcp_server"],
      "env": {
        "UMP_DATA_DIR": "~/.ump/data"
      }
    }
  }
}
```

### Cursor

Add to `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "ump": {
      "command": "python",
      "args": ["-m", "ump.integrations.mcp_server"],
      "env": {
        "UMP_DATA_DIR": "~/.ump/data"
      }
    }
  }
}
```

Both tools share the same MCP server and the same data store — a decision made in Claude is instantly available in Cursor.

## CLI Commands

| Command | Description |
|---------|-------------|
| `ump init` | Register current directory as a project |
| `ump scan` | Rescan codebase and refresh memory |
| `ump search QUERY` | Semantic search over stored memories |
| `ump add --type TYPE CONTENT` | Store a memory entry |
| `ump list` | Show recent entries |
| `ump project info` | Display full project context |
| `ump prefs set KEY VALUE` | Set a preference |
| `ump prefs get KEY` | Get a preference |
| `ump serve` | Start REST API server |
| `ump export` | Export memories as JSON |

## MCP Tools (available to AI agents)

| Tool | Description |
|------|-------------|
| `ump_search` | Search memory by natural language |
| `ump_add_memory` | Store a new memory entry |
| `ump_get_project` | Get project context and conventions |
| `ump_add_decision` | Record an architectural decision |
| `ump_get_preferences` | Retrieve user preferences |
| `ump_set_preference` | Set a user preference |
| `ump_recent_context` | Get recent memories for continuity |

## Architecture

```
┌─────────────┐  ┌─────────────┐
│ Claude Code  │  │   Cursor    │
└──────┬───────┘  └──────┬──────┘
       │    MCP (stdio)  │
       └────────┬────────┘
                │
         ┌──────▼──────┐
         │  MCP Server  │
         └──────┬───────┘
                │
     ┌──────────┼──────────┐
     │          │          │
┌────▼────┐ ┌──▼───┐ ┌────▼─────┐
│ ChromaDB │ │SQLite│ │Embeddings│
│ (vectors)│ │(CRUD)│ │(local ML)│
└──────────┘ └──────┘ └──────────┘
```

## Development

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

## Tech Stack

- **Python 3.11+** with FastAPI, Typer, Pydantic
- **ChromaDB** for vector storage and semantic search
- **SQLite** (WAL mode) for structured data
- **sentence-transformers** (all-MiniLM-L6-v2) for local embeddings
- **MCP** (Model Context Protocol) for AI tool integration
