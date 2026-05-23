# linggongMVP

Current version: `v0.1.0`  
Status: frozen MVP release.

linggongMVP is a local code-fact lookup tool for AI coding assistants.

It scans a target project, stores code facts in a project-local SQLite database,
and exposes lookup tools so an AI assistant can verify classes, functions,
fields, interfaces, components, hooks, signatures, file paths, and simple
relations before editing code.

The main README is Chinese: [README.md](README.md)

## What It Solves

AI coding assistants often guess that a field, function, type, or component
exists. linggongMVP gives the assistant a structured fact layer:

- `search_code`: find whether an entity exists and where it lives.
- `get_entity_detail`: inspect one entity's signature, fields, relations, and file path.
- `sync_codebase`: rescan the project and refresh the knowledge database.

## Supported Scope

Supported:

- Python: classes, Pydantic-style models, enums, functions, methods, fields,
  FastAPI-style API endpoints, and local imports.
- TypeScript / TSX: interfaces, type aliases, enums, functions, React
  components, hooks, fields, and local imports.
- Relations: `has_field`, `inherits`.

Not supported in this MVP:

- Interface-alignment proof.
- Call graphs or impact analysis.
- Vector search.
- Web UI.
- Automatic Claude Code configuration.
- Git hooks.
- Global shared knowledge database.
- Markdown / YAML / JSON semantic indexing.

## Install

From this repository:

```bash
pip install -e .
```

Check the CLI:

```bash
linggong-mvp --help
```

Expected commands:

```text
init-project
serve
sync
```

## Initialize a Target Project

```bash
linggong-mvp init-project --project-root /path/to/project
```

This creates project-local rules, prompts, and `.linggongMVP/config.yaml`.

Edit `.linggongMVP/config.yaml` so the include patterns match the target
project layout.

## Sync Code Facts

```bash
linggong-mvp sync --project-root /path/to/project
```

Expected:

- `ok=true`
- `files_scanned > 0`
- `nodes_count > 0`
- `.linggongMVP/knowledge.db` exists in the target project

## Quick Python Check

Run this from the target project root after syncing:

```python
from pathlib import Path
from linggong_mvp.tools import search_code_tool

root = Path(".")
print(search_code_tool({"name": "ProjectManager"}, root))
```

## Claude Code MCP

Use this MCP command:

```bash
linggong-mvp serve --project-root /path/to/project
```

Project `.mcp.json` example:

```json
{
  "mcpServers": {
    "linggongMVP": {
      "type": "stdio",
      "command": "python",
      "args": [
        "-m",
        "linggong_mvp",
        "serve",
        "--project-root",
        "/path/to/project"
      ],
      "env": {}
    }
  }
}
```

`serve` is a stdio MCP server. If you run it manually, it waits for an MCP
client and may appear idle. That is normal.

## Release Boundary

`v0.1.0` is frozen. New parser coverage, call graphs, hooks, UI, vector search,
or project-management features should be done in a later version.
