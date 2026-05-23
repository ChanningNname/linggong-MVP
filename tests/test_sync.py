import json
import sqlite3
from pathlib import Path

import linggong_mvp.sync as sync_module
from linggong_mvp.models import CodeEdge, CodeNode, ParseResult
from linggong_mvp.sync import sync_codebase
from linggong_mvp.storage import KnowledgeStore


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "sample_project"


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


def test_sync_codebase_parses_python_files_and_persists_inherits_edges() -> None:
    result = sync_codebase(FIXTURE_ROOT)

    assert result["ok"] is True
    assert result["stats"]["files_scanned"] >= 2
    assert result["stats"]["nodes_count"] > 0
    assert result["stats"]["edges_count"] > 0
    assert result["stats"]["errors_count"] == 0

    store = KnowledgeStore(FIXTURE_ROOT / ".linggongMVP" / "knowledge.db")
    user_create = store.get_node("src/backend/models.py::model::UserCreate")
    assert user_create["type"] == "model"

    relations = store.get_relations("src/backend/models.py::class::UserService")
    inherits_targets = [
        relation["target"]["id"]
        for relation in relations["outgoing"]
        if relation["relation_type"] == "inherits"
    ]
    assert inherits_targets == ["src/backend/models.py::class::AuditBase"]


def test_sync_codebase_parses_typescript_files() -> None:
    result = sync_codebase(FIXTURE_ROOT)

    assert result["ok"] is True
    assert result["stats"]["files_scanned"] == 5
    assert result["stats"]["nodes_count"] > 12
    assert result["stats"]["edges_count"] > 5
    assert result["stats"]["errors_count"] == 0

    store = KnowledgeStore(FIXTURE_ROOT / ".linggongMVP" / "knowledge.db")
    assert store.get_node("src/frontend/types.ts::interface::UserDTO")["type"] == "interface"
    user_relations = store.get_relations("src/frontend/types.ts::interface::UserDTO")
    interface_inherits_targets = [
        relation["target"]["id"]
        for relation in user_relations["outgoing"]
        if relation["relation_type"] == "inherits"
    ]
    assert interface_inherits_targets == [
        "src/frontend/types.ts::interface::EntityBase"
    ]
    assert (
        store.get_node("src/frontend/UserCard.tsx::component::UserCard")["type"]
        == "component"
    )


def test_sync_codebase_reports_persisted_edge_count(tmp_path: Path, monkeypatch) -> None:
    write_empty_project_config(tmp_path)
    source_file = tmp_path / "src" / "sample.py"
    source_file.write_text("", encoding="utf-8")
    owner = CodeNode(
        id="src/sample.py::class::Owner",
        type="class",
        name="Owner",
        file_path="src/sample.py",
        language="python",
    )
    valid_edge = CodeEdge(owner.id, owner.id, "inherits")
    missing_target_edge = CodeEdge(
        owner.id,
        "src/sample.py::class::Missing",
        "inherits",
    )

    class StubParser:
        def parse_file(self, file_path, project_root):
            return ParseResult(
                nodes=[owner],
                edges=[valid_edge, missing_target_edge],
                errors=[],
            )

    monkeypatch.setattr(sync_module, "PythonParser", lambda: StubParser())
    monkeypatch.setattr(sync_module, "_build_inherits_edges", lambda nodes: [])

    result = sync_codebase(tmp_path)
    store = KnowledgeStore(tmp_path / ".linggongMVP" / "knowledge.db")

    assert result["stats"]["edges_count"] == 1
    assert store.get_latest_sync_state()["edges_count"] == 1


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
