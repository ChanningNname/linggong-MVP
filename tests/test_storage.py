from pathlib import Path

from linggong_mvp.models import CodeEdge, CodeNode, ParseError
from linggong_mvp.storage import KnowledgeStore


def make_store(tmp_path: Path) -> KnowledgeStore:
    store = KnowledgeStore(tmp_path / ".linggongMVP" / "knowledge.db")
    store.initialize()
    return store


def test_initialize_creates_database_schema(tmp_path: Path) -> None:
    db_path = tmp_path / ".linggongMVP" / "knowledge.db"
    store = KnowledgeStore(db_path)

    store.initialize()

    assert db_path.exists()


def test_replace_all_persists_nodes_edges_errors_and_sync_state(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    owner = CodeNode(
        id="src/models.py::model::User",
        type="model",
        name="User",
        qualified_name="User",
        file_path="src/models.py",
        language="python",
        line_start=1,
        line_end=4,
        signature="class User(BaseModel)",
        metadata={"bases": ["BaseModel"]},
    )
    field = CodeNode(
        id="src/models.py::field::User.name",
        type="field",
        name="name",
        qualified_name="User.name",
        file_path="src/models.py",
        language="python",
        line_start=2,
        line_end=2,
        signature="name: str",
        metadata={
            "owner_id": owner.id,
            "owner_name": "User",
            "type_hint": "str",
            "required": True,
            "default": None,
        },
    )
    edge = CodeEdge(source_id=owner.id, target_id=field.id, relation_type="has_field")
    error = ParseError(file_path="src/broken.py", message="invalid syntax", line_number=3)

    store.replace_all([owner, field], [edge], [error], "v1", files_scanned=2, duration_ms=7)

    assert store.get_node(owner.id)["metadata"] == {"bases": ["BaseModel"]}
    assert store.get_fields(owner.id) == [
        {
            "id": field.id,
            "name": "name",
            "type_hint": "str",
            "required": True,
            "default": None,
        }
    ]
    assert store.get_relations(owner.id)["outgoing"][0]["target"]["id"] == field.id
    assert store.get_latest_sync_state()["sync_version"] == "v1"
    assert store.get_latest_sync_state()["errors_count"] == 1


def test_replace_all_filters_edges_that_reference_missing_nodes(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    node = CodeNode(
        id="src/service.py::function::run",
        type="function",
        name="run",
        file_path="src/service.py",
        language="python",
    )
    missing_edge = CodeEdge(
        source_id=node.id,
        target_id="src/missing.py::class::Missing",
        relation_type="inherits",
    )

    store.replace_all([node], [missing_edge], [], "v1", files_scanned=1, duration_ms=1)

    assert store.get_relations(node.id) == {"outgoing": [], "incoming": []}


def test_search_nodes_filters_case_insensitively_and_caps_limit(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    nodes = [
        CodeNode(
            id="src/b.py::function::User",
            type="function",
            name="User",
            file_path="src/b.py",
            language="python",
        ),
        CodeNode(
            id="src/a.py::model::UserProfile",
            type="model",
            name="UserProfile",
            file_path="src/a.py",
            language="python",
        ),
        CodeNode(
            id="src/c.ts::interface::CurrentUser",
            type="interface",
            name="CurrentUser",
            file_path="src/c.ts",
            language="typescript",
        ),
    ]
    store.replace_all(nodes, [], [], "v1", files_scanned=3, duration_ms=1)

    results = store.search_nodes(name="user", limit=999)

    assert [item["id"] for item in results] == [
        "src/b.py::function::User",
        "src/a.py::model::UserProfile",
        "src/c.ts::interface::CurrentUser",
    ]
    assert all("metadata" in item for item in results)


def test_search_nodes_filters_type_file_path_and_language(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.replace_all(
        [
            CodeNode(
                id="src/a.py::model::User",
                type="model",
                name="User",
                file_path="src/a.py",
                language="python",
            ),
            CodeNode(
                id="src/a.ts::interface::User",
                type="interface",
                name="User",
                file_path="src/a.ts",
                language="typescript",
            ),
        ],
        [],
        [],
        "v1",
        files_scanned=2,
        duration_ms=1,
    )

    results = store.search_nodes(type="interface", file_path="A.TS", language="typescript")

    assert [item["id"] for item in results] == ["src/a.ts::interface::User"]


def test_replace_all_removes_previous_nodes_but_keeps_sync_history(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    first = CodeNode(
        id="src/old.py::function::old",
        type="function",
        name="old",
        file_path="src/old.py",
        language="python",
    )
    second = CodeNode(
        id="src/new.py::function::new",
        type="function",
        name="new",
        file_path="src/new.py",
        language="python",
    )

    store.replace_all([first], [], [], "v1", files_scanned=1, duration_ms=1)
    store.replace_all([second], [], [], "v2", files_scanned=1, duration_ms=1)

    assert store.get_node(first.id) is None
    assert store.get_node(second.id)["name"] == "new"
    assert store.get_latest_sync_state()["sync_version"] == "v2"
