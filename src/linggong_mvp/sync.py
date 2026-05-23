from __future__ import annotations

import time
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from linggong_mvp.config import ConfigError, iter_source_files, load_project_config
from linggong_mvp.storage import KnowledgeStore


def sync_codebase(project_root: Path) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        config = load_project_config(project_root)
        source_files = iter_source_files(config)
        sync_version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        duration_ms = int((time.perf_counter() - started) * 1000)
        store = KnowledgeStore(config.db_path)
        store.replace_all(
            nodes=[],
            edges=[],
            errors=[],
            sync_version=sync_version,
            files_scanned=len(source_files),
            duration_ms=duration_ms,
        )
        return {
            "ok": True,
            "sync_version": sync_version,
            "stats": {
                "files_scanned": len(source_files),
                "nodes_count": 0,
                "edges_count": 0,
                "errors_count": 0,
            },
            "errors": [],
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
