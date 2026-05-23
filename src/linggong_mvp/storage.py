from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from linggong_mvp.models import CodeEdge, CodeNode, ParseError

ALLOWED_RELATION_TYPES = {"has_field", "inherits"}


class KnowledgeStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)

    def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS nodes (
                  id TEXT PRIMARY KEY,
                  type TEXT NOT NULL,
                  name TEXT NOT NULL,
                  qualified_name TEXT,
                  file_path TEXT NOT NULL,
                  language TEXT NOT NULL,
                  line_start INTEGER,
                  line_end INTEGER,
                  signature TEXT,
                  metadata_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE TABLE IF NOT EXISTS edges (
                  source_id TEXT NOT NULL,
                  target_id TEXT NOT NULL,
                  relation_type TEXT NOT NULL,
                  metadata_json TEXT NOT NULL DEFAULT '{}',
                  PRIMARY KEY (source_id, target_id, relation_type)
                );

                CREATE TABLE IF NOT EXISTS sync_state (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  sync_version TEXT NOT NULL,
                  files_scanned INTEGER NOT NULL,
                  nodes_count INTEGER NOT NULL,
                  edges_count INTEGER NOT NULL,
                  errors_count INTEGER NOT NULL,
                  duration_ms INTEGER NOT NULL,
                  synced_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS parse_errors (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  sync_version TEXT NOT NULL,
                  file_path TEXT NOT NULL,
                  message TEXT NOT NULL,
                  line_number INTEGER
                );

                CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(type);
                CREATE INDEX IF NOT EXISTS idx_nodes_name ON nodes(name);
                CREATE INDEX IF NOT EXISTS idx_nodes_file_path ON nodes(file_path);
                CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source_id);
                CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target_id);
                CREATE INDEX IF NOT EXISTS idx_edges_relation_type ON edges(relation_type);
                """
            )

    def replace_all(
        self,
        nodes: list[CodeNode],
        edges: list[CodeEdge],
        errors: list[ParseError],
        sync_version: str,
        files_scanned: int,
        duration_ms: int,
    ) -> None:
        self.initialize()
        node_ids = {node.id for node in nodes}
        valid_edges = [
            edge
            for edge in edges
            if edge.relation_type in ALLOWED_RELATION_TYPES
            and edge.source_id in node_ids
            and edge.target_id in node_ids
        ]
        synced_at = datetime.now(timezone.utc).isoformat()

        with self._connect() as connection:
            with connection:
                connection.execute("DELETE FROM edges")
                connection.execute("DELETE FROM nodes")
                connection.execute("DELETE FROM parse_errors")
                connection.executemany(
                    """
                    INSERT INTO nodes (
                      id, type, name, qualified_name, file_path, language,
                      line_start, line_end, signature, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            node.id,
                            node.type,
                            node.name,
                            node.qualified_name,
                            node.file_path,
                            node.language,
                            node.line_start,
                            node.line_end,
                            node.signature,
                            _json_dumps(node.metadata),
                        )
                        for node in nodes
                    ],
                )
                connection.executemany(
                    """
                    INSERT INTO edges (
                      source_id, target_id, relation_type, metadata_json
                    ) VALUES (?, ?, ?, ?)
                    """,
                    [
                        (
                            edge.source_id,
                            edge.target_id,
                            edge.relation_type,
                            _json_dumps(edge.metadata),
                        )
                        for edge in valid_edges
                    ],
                )
                connection.executemany(
                    """
                    INSERT INTO parse_errors (
                      sync_version, file_path, message, line_number
                    ) VALUES (?, ?, ?, ?)
                    """,
                    [
                        (
                            sync_version,
                            error.file_path,
                            error.message,
                            error.line_number,
                        )
                        for error in errors
                    ],
                )
                connection.execute(
                    """
                    INSERT INTO sync_state (
                      sync_version, files_scanned, nodes_count, edges_count,
                      errors_count, duration_ms, synced_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sync_version,
                        files_scanned,
                        len(nodes),
                        len(valid_edges),
                        len(errors),
                        duration_ms,
                        synced_at,
                    ),
                )

    def search_nodes(
        self,
        name: str | None = None,
        type: str | None = None,
        file_path: str | None = None,
        language: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clamped_limit = max(0, min(limit, 200))
        clauses: list[str] = []
        values: list[Any] = []
        if name:
            clauses.append("lower(name) LIKE ?")
            values.append(f"%{name.lower()}%")
        if type:
            clauses.append("type = ?")
            values.append(type)
        if file_path:
            clauses.append("lower(file_path) LIKE ?")
            values.append(f"%{file_path.lower()}%")
        if language:
            clauses.append("language = ?")
            values.append(language)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        exact_name = name or ""
        query = f"""
            SELECT *
            FROM nodes
            {where_sql}
            ORDER BY
              CASE WHEN lower(name) = lower(?) THEN 0 ELSE 1 END,
              file_path ASC,
              type ASC,
              name ASC,
              id ASC
            LIMIT ?
        """
        with self._connect() as connection:
            rows = connection.execute(query, [*values, exact_name, clamped_limit]).fetchall()
        return [_node_row_to_dict(row) for row in rows]

    def get_node(self, node_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM nodes WHERE id = ?", (node_id,)).fetchone()
        return _node_row_to_dict(row) if row else None

    def get_fields(self, node_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM nodes
                WHERE type = 'field'
                ORDER BY file_path ASC, line_start ASC, name ASC, id ASC
                """
            ).fetchall()

        fields: list[dict[str, Any]] = []
        for row in rows:
            node = _node_row_to_dict(row)
            metadata = node["metadata"]
            if metadata.get("owner_id") == node_id:
                fields.append(
                    {
                        "id": node["id"],
                        "name": node["name"],
                        "type_hint": metadata.get("type_hint"),
                        "required": metadata.get("required"),
                        "default": metadata.get("default"),
                    }
                )
        return fields

    def get_relations(self, node_id: str) -> dict[str, list[dict[str, Any]]]:
        with self._connect() as connection:
            outgoing_rows = connection.execute(
                """
                SELECT
                  edges.source_id,
                  edges.target_id,
                  edges.relation_type,
                  target.id AS target_id_value,
                  target.type AS target_type,
                  target.name AS target_name,
                  target.file_path AS target_file_path,
                  target.signature AS target_signature
                FROM edges
                JOIN nodes AS target ON target.id = edges.target_id
                WHERE edges.source_id = ?
                ORDER BY edges.relation_type ASC, target.file_path ASC, target.name ASC, target.id ASC
                """,
                (node_id,),
            ).fetchall()
            incoming_rows = connection.execute(
                """
                SELECT
                  edges.source_id,
                  edges.target_id,
                  edges.relation_type,
                  source.id AS source_id_value,
                  source.type AS source_type,
                  source.name AS source_name,
                  source.file_path AS source_file_path,
                  source.signature AS source_signature
                FROM edges
                JOIN nodes AS source ON source.id = edges.source_id
                WHERE edges.target_id = ?
                ORDER BY edges.relation_type ASC, source.file_path ASC, source.name ASC, source.id ASC
                """,
                (node_id,),
            ).fetchall()

        return {
            "outgoing": [
                {
                    "source_id": row["source_id"],
                    "target_id": row["target_id"],
                    "relation_type": row["relation_type"],
                    "target": {
                        "id": row["target_id_value"],
                        "type": row["target_type"],
                        "name": row["target_name"],
                        "file_path": row["target_file_path"],
                        "signature": row["target_signature"],
                    },
                }
                for row in outgoing_rows
            ],
            "incoming": [
                {
                    "source_id": row["source_id"],
                    "target_id": row["target_id"],
                    "relation_type": row["relation_type"],
                    "source": {
                        "id": row["source_id_value"],
                        "type": row["source_type"],
                        "name": row["source_name"],
                        "file_path": row["source_file_path"],
                        "signature": row["source_signature"],
                    },
                }
                for row in incoming_rows
            ],
        }

    def get_latest_sync_state(self) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM sync_state
                ORDER BY id DESC
                LIMIT 1
                """
            ).fetchone()
        return dict(row) if row else None

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection


def _node_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "type": row["type"],
        "name": row["name"],
        "qualified_name": row["qualified_name"],
        "file_path": row["file_path"],
        "language": row["language"],
        "line_start": row["line_start"],
        "line_end": row["line_end"],
        "signature": row["signature"],
        "metadata": json.loads(row["metadata_json"]),
    }


def _json_dumps(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
