from __future__ import annotations

from pathlib import Path
from typing import Any, get_args

from linggong_mvp.config import ConfigError, load_project_config
from linggong_mvp.models import Language, NodeType
from linggong_mvp.storage import KnowledgeStore
from linggong_mvp.sync import sync_codebase

NODE_TYPES = set(get_args(NodeType))
LANGUAGES = set(get_args(Language))


def search_code_tool(args: dict[str, Any], project_root: Path) -> dict[str, Any]:
    config_or_error = _load_config_or_error(project_root)
    if isinstance(config_or_error, dict):
        return config_or_error
    config = config_or_error
    if not config.db_path.exists():
        return _error("DATABASE_NOT_FOUND", "Run sync_codebase first.")

    name = args.get("name")
    if name is not None and not isinstance(name, str):
        return _error("INVALID_ARGUMENT", "name must be a string or null.")
    file_path = args.get("file_path")
    if file_path is not None and not isinstance(file_path, str):
        return _error("INVALID_ARGUMENT", "file_path must be a string or null.")
    node_type = args.get("type")
    if node_type is not None and node_type not in NODE_TYPES:
        return _error("INVALID_ARGUMENT", "type must be one of the supported node types.")
    language = args.get("language")
    if language is not None and language not in LANGUAGES:
        return _error("INVALID_ARGUMENT", "language must be 'python' or 'typescript'.")
    limit = args.get("limit", 50)
    if limit is None:
        limit = 50
    if type(limit) is not int:
        return _error("INVALID_ARGUMENT", "limit must be an integer.")
    if limit < 0 or limit > 200:
        return _error("INVALID_ARGUMENT", "limit must be between 0 and 200.")

    store = KnowledgeStore(config.db_path)
    items = store.search_nodes(
        name=name,
        type=node_type,
        file_path=file_path,
        language=language,
        limit=limit,
    )
    sync_state = store.get_latest_sync_state()
    return {
        "ok": True,
        "sync_version": sync_state["sync_version"] if sync_state else None,
        "count": len(items),
        "items": items,
    }


def get_entity_detail_tool(args: dict[str, Any], project_root: Path) -> dict[str, Any]:
    config_or_error = _load_config_or_error(project_root)
    if isinstance(config_or_error, dict):
        return config_or_error
    config = config_or_error
    if not config.db_path.exists():
        return _error("DATABASE_NOT_FOUND", "Run sync_codebase first.")

    entity_id = args.get("entity_id")
    if not isinstance(entity_id, str) or not entity_id.strip():
        return _error("INVALID_ARGUMENT", "entity_id must be a non-empty string.")
    include_relations = args.get("include_relations", True)
    if include_relations is None:
        include_relations = True
    if not isinstance(include_relations, bool):
        return _error("INVALID_ARGUMENT", "include_relations must be a boolean.")

    store = KnowledgeStore(config.db_path)
    entity = store.get_node(entity_id)
    if entity is None:
        return _error("ENTITY_NOT_FOUND", f"Entity not found: {entity_id}")
    sync_state = store.get_latest_sync_state()
    return {
        "ok": True,
        "sync_version": sync_state["sync_version"] if sync_state else None,
        "entity": entity,
        "fields": store.get_fields(entity_id),
        "relations": store.get_relations(entity_id)
        if include_relations
        else {"outgoing": [], "incoming": []},
    }


def sync_codebase_tool(args: dict[str, Any], project_root: Path) -> dict[str, Any]:
    if args:
        return _error("INVALID_ARGUMENT", "sync_codebase does not accept arguments.")
    return sync_codebase(project_root)


def _load_config_or_error(project_root: Path):
    try:
        return load_project_config(project_root)
    except ConfigError as exc:
        return _error("CONFIG_NOT_FOUND", str(exc))


def _error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}
