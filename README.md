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

Phase 1 provides the Python package skeleton, project configuration loading, SQLite storage, and an empty full-sync flow. It does not implement parsers, MCP server registration, project initialization templates, hooks, interface alignment proof, call graphs, vector search, or global project management.
