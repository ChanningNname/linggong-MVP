# linggongMVP

## Install

```bash
pip install -e .
```

## Initialize a target project

```bash
linggong-mvp init-project --project-root /path/to/project
```

## Sync code facts

```bash
linggong-mvp sync --project-root /path/to/project
```

## Claude Code MCP

Use `linggong-mvp serve --project-root /path/to/project` as the MCP server command.

## MVP Boundary

This tool records code facts for Claude Code lookup. It does not prove interface alignment, build a call graph, run hooks, or manage multiple projects globally.
