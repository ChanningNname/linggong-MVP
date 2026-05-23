from __future__ import annotations

import time
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from linggong_mvp.config import ConfigError, iter_source_files, load_project_config
from linggong_mvp.models import CodeEdge, CodeNode, ParseError
from linggong_mvp.parser.python_parser import PythonParser
from linggong_mvp.parser.typescript_parser import TypeScriptParser
from linggong_mvp.storage import KnowledgeStore


INHERITABLE_NODE_TYPES = {"class", "model", "interface"}


def sync_codebase(project_root: Path) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        config = load_project_config(project_root)
        source_files = iter_source_files(config)
        sync_version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        nodes: list[CodeNode] = []
        edges: list[CodeEdge] = []
        errors: list[ParseError] = []
        python_parser = PythonParser()
        typescript_parser = TypeScriptParser()
        for source_file in source_files:
            if source_file.suffix == ".py":
                parser = python_parser
            elif source_file.suffix in {".ts", ".tsx"}:
                parser = typescript_parser
            else:
                continue
            result = parser.parse_file(source_file, config.project_root)
            nodes.extend(result.nodes)
            edges.extend(result.edges)
            errors.extend(result.errors)
        edges.extend(_build_inherits_edges(nodes))
        edges = _filter_persistable_edges(nodes, edges)
        duration_ms = int((time.perf_counter() - started) * 1000)
        store = KnowledgeStore(config.db_path)
        store.replace_all(
            nodes=nodes,
            edges=edges,
            errors=errors,
            sync_version=sync_version,
            files_scanned=len(source_files),
            duration_ms=duration_ms,
        )
        return {
            "ok": True,
            "sync_version": sync_version,
            "stats": {
                "files_scanned": len(source_files),
                "nodes_count": len(nodes),
                "edges_count": len(edges),
                "errors_count": len(errors),
            },
            "errors": [
                {
                    "file_path": error.file_path,
                    "message": error.message,
                    "line_number": error.line_number,
                }
                for error in errors
            ],
            "duration_ms": duration_ms,
        }
    except (ConfigError, OSError, sqlite3.Error) as exc:
        return {
            "ok": False,
            "error": {
                "code": "SYNC_FAILED",
                "message": str(exc),
            },
        }


def _build_inherits_edges(nodes: list[CodeNode]) -> list[CodeEdge]:
    candidates: dict[str, dict[str, CodeNode]] = {}
    for node in nodes:
        if node.type not in INHERITABLE_NODE_TYPES:
            continue
        candidates.setdefault(node.name, {})[node.id] = node
        if node.qualified_name:
            candidates.setdefault(node.qualified_name, {})[node.id] = node

    edges: list[CodeEdge] = []
    existing = {(edge.source_id, edge.target_id, edge.relation_type) for edge in edges}
    for node in nodes:
        if node.type not in INHERITABLE_NODE_TYPES:
            continue
        for base in node.metadata.get("bases", []):
            base_name = str(base).split(".")[-1]
            matches = list(candidates.get(base_name, {}).values())
            if len(matches) != 1:
                continue
            target = matches[0]
            key = (node.id, target.id, "inherits")
            if node.id == target.id or key in existing:
                continue
            existing.add(key)
            edges.append(CodeEdge(node.id, target.id, "inherits"))
    return edges


def _filter_persistable_edges(nodes: list[CodeNode], edges: list[CodeEdge]) -> list[CodeEdge]:
    node_ids = {node.id for node in nodes}
    return [
        edge
        for edge in edges
        if edge.relation_type in {"has_field", "inherits"}
        and edge.source_id in node_ids
        and edge.target_id in node_ids
    ]
