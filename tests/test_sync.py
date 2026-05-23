import json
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
