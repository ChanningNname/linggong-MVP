import json
import sqlite3
from pathlib import Path

from linggong_mvp.sync import sync_codebase


def write_empty_project_config(project_root: Path) -> None:
    config_dir = project_root / ".linggongMVP"
    config_dir.mkdir(parents=True)
    (project_root / "src").mkdir()
    (config_dir / "config.yaml").write_text(
        """
project:
  root: "."
parse:
  include:
    - "src/**/*.py"
    - "src/**/*.ts"
    - "src/**/*.tsx"
  exclude:
    - "**/.git/**"
    - "**/.venv/**"
    - "**/node_modules/**"
    - "**/__pycache__/**"
    - "**/dist/**"
    - "**/build/**"
    - "**/*.test.ts"
    - "**/*.spec.ts"
    - "**/test_*.py"
storage:
  db_path: ".linggongMVP/knowledge.db"
""".strip(),
        encoding="utf-8",
    )


def test_sync_codebase_succeeds_for_empty_project_and_creates_database(tmp_path: Path) -> None:
    write_empty_project_config(tmp_path)

    result = sync_codebase(tmp_path)

    assert result["ok"] is True
    assert result["stats"] == {
        "files_scanned": 0,
        "nodes_count": 0,
        "edges_count": 0,
        "errors_count": 0,
    }
    assert result["errors"] == []
    assert isinstance(result["sync_version"], str)
    assert isinstance(result["duration_ms"], int)
    assert (tmp_path / ".linggongMVP" / "knowledge.db").exists()
    json.dumps(result)


def test_sync_codebase_returns_sync_failed_without_creating_database_for_missing_config(
    tmp_path: Path,
) -> None:
    result = sync_codebase(tmp_path)

    assert result["ok"] is False
    assert result["error"]["code"] == "SYNC_FAILED"
    assert ".linggongMVP/config.yaml" in result["error"]["message"]
    assert not (tmp_path / ".linggongMVP" / "knowledge.db").exists()


def test_sync_codebase_returns_sync_failed_when_database_cannot_open(
    tmp_path: Path,
    monkeypatch,
) -> None:
    write_empty_project_config(tmp_path)

    def raise_sqlite_error(*args, **kwargs):
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr(sqlite3, "connect", raise_sqlite_error)

    result = sync_codebase(tmp_path)

    assert result == {
        "ok": False,
        "error": {
            "code": "SYNC_FAILED",
            "message": "unable to open database file",
        },
    }


def test_runtime_code_uses_python_310_compatible_utc_api() -> None:
    package_root = Path(__file__).parents[1] / "src" / "linggong_mvp"

    runtime_source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in package_root.glob("*.py")
        if path.name not in {"__init__.py"}
    )

    assert "from datetime import UTC" not in runtime_source
    assert "datetime.UTC" not in runtime_source
