# linggongMVP

## Install

```bash
pip install -e ".[dev]"
```

## Sync code facts

```bash
linggong-mvp sync --project-root /path/to/project
```

## MVP Boundary

Current implementation covers Phase 3: Python package skeleton, project configuration loading, SQLite storage, Python and TypeScript/TSX source parsing, full sync into the project knowledge database, and ordinary Python functions for searching and reading entity details. It does not implement MCP server registration, project initialization templates, hooks, interface alignment proof, call graphs, vector search, or global project management.
