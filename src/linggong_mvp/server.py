from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable

from mcp.server.fastmcp import FastMCP

from linggong_mvp.config import resolve_project_root
from linggong_mvp.tools import (
    get_entity_detail_tool,
    search_code_tool,
    sync_codebase_tool,
)


def resolve_server_project_root(project_root: str | Path | None) -> Path:
    if project_root is not None:
        return resolve_project_root(project_root)
    env_project_root = os.environ.get("LINGGONG_MVP_PROJECT_ROOT")
    if env_project_root:
        return resolve_project_root(env_project_root)
    return resolve_project_root(Path.cwd())


def create_server(
    project_root: str | Path | None = None,
    *,
    mcp_factory: Callable[[str], Any] = FastMCP,
) -> Any:
    resolved_root = resolve_server_project_root(project_root)
    server = mcp_factory("linggongMVP")

    @server.tool(
        name="search_code",
        description="Search code entities stored in the linggongMVP knowledge database.",
    )
    def search_code(
        name: str | None = None,
        type: str | None = None,
        file_path: str | None = None,
        language: str | None = None,
        limit: int | None = 50,
    ) -> dict[str, Any]:
        return search_code_tool(
            {
                "name": name,
                "type": type,
                "file_path": file_path,
                "language": language,
                "limit": limit,
            },
            resolved_root,
        )

    @server.tool(
        name="get_entity_detail",
        description="Return one code entity with fields and optional direct relations.",
    )
    def get_entity_detail(
        entity_id: str,
        include_relations: bool | None = True,
    ) -> dict[str, Any]:
        return get_entity_detail_tool(
            {
                "entity_id": entity_id,
                "include_relations": include_relations,
            },
            resolved_root,
        )

    @server.tool(
        name="sync_codebase",
        description="Refresh the linggongMVP knowledge database for this project.",
    )
    def sync_codebase() -> dict[str, Any]:
        return sync_codebase_tool({}, resolved_root)

    return server


def serve(
    project_root: str | Path | None = None,
    *,
    mcp_factory: Callable[[str], Any] = FastMCP,
) -> Any:
    server = create_server(project_root, mcp_factory=mcp_factory)
    server.run(transport="stdio")
    return server
