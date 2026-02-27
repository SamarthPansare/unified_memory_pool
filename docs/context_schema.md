# UMP Context Schema

## Memory Entry Types

| Type | Purpose | Example |
|------|---------|---------|
| `decision` | Architectural or design decision | "Using PostgreSQL because we need JSONB support" |
| `snippet` | Reusable code pattern | "Auth middleware pattern for FastAPI" |
| `preference` | User or project preference | "Always use single quotes in TypeScript" |
| `conversation_summary` | Summary of an AI session | "Discussed and implemented the login flow" |
| `note` | Free-form note or TODO | "API rate limit is 100 requests/min" |
| `error_resolution` | How a bug was fixed | "Fixed CORS by adding origin regex pattern" |
| `convention` | Coding standard or project convention | "All API responses use snake_case keys" |

## Memory Entry Fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `id` | string (UUID) | auto | Unique identifier |
| `content` | string | yes | The actual content (gets embedded for search) |
| `entry_type` | enum | yes | One of the types above |
| `project_id` | string | no | Associated project (null = global) |
| `tags` | list[string] | no | Searchable tags |
| `source` | string | no | Origin: "claude", "cursor", "manual", "mcp" |
| `metadata` | dict | no | Arbitrary key-value pairs |
| `created_at` | datetime | auto | UTC timestamp |
| `updated_at` | datetime | auto | UTC timestamp |

## Project Fields

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | Unique identifier |
| `name` | string | Project name |
| `path` | string | Absolute filesystem path |
| `description` | string | From README or manual entry |
| `languages` | list[string] | Detected programming languages |
| `frameworks` | list[string] | Detected frameworks |
| `conventions` | dict | Config files, style rules, etc. |

## Storage

- **Vector store** (ChromaDB): All memory entries with embeddings for semantic search
- **Structured store** (SQLite): Projects, decisions, and user preferences with relational queries
- **Embeddings**: all-MiniLM-L6-v2 (384 dimensions, cosine similarity)
