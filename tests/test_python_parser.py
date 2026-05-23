from pathlib import Path

from linggong_mvp.parser.python_parser import PythonParser


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "sample_project"


def parse_fixture(relative_path: str):
    parser = PythonParser()
    return parser.parse_file(FIXTURE_ROOT / relative_path, FIXTURE_ROOT)


def nodes_by_id(result):
    return {node.id: node for node in result.nodes}


def test_python_parser_extracts_classes_models_enums_methods_fields_and_relations() -> None:
    result = parse_fixture("src/backend/models.py")
    nodes = nodes_by_id(result)

    user_create = nodes["src/backend/models.py::model::UserCreate"]
    assert user_create.type == "model"
    assert user_create.name == "UserCreate"
    assert user_create.qualified_name == "UserCreate"
    assert user_create.metadata == {"bases": ["BaseModel"]}
    assert user_create.signature == "class UserCreate(BaseModel)"

    assert "src/backend/models.py::class::UserCreate" not in nodes

    enum = nodes["src/backend/models.py::enum::UserState"]
    assert enum.metadata == {"values": ["active", "disabled"]}
    assert enum.signature == "enum UserState = active | disabled"

    service = nodes["src/backend/models.py::class::UserService"]
    assert service.metadata == {"bases": ["AuditBase"]}

    method = nodes["src/backend/models.py::method::UserService.get_user"]
    assert method.name == "get_user"
    assert method.qualified_name == "UserService.get_user"
    assert method.metadata == {
        "params": ["self", "user_id: str"],
        "return_type": "UserCreate",
        "is_async": False,
    }
    assert method.signature == "UserService.get_user(self, user_id: str) -> UserCreate"

    name_field = nodes["src/backend/models.py::field::UserCreate.name"]
    assert name_field.metadata == {
        "owner_id": "src/backend/models.py::model::UserCreate",
        "owner_name": "UserCreate",
        "type_hint": "str",
        "required": True,
        "default": None,
    }
    assert name_field.signature == "name: str"

    age_field = nodes["src/backend/models.py::field::UserCreate.age"]
    assert age_field.metadata["type_hint"] == "int | None"
    assert age_field.metadata["required"] is False
    assert age_field.metadata["default"] == "None"
    assert age_field.signature == "age: int | None = None"

    class_field = nodes["src/backend/models.py::field::UserService.cache_name"]
    assert class_field.metadata["required"] is None
    assert class_field.metadata["default"] == "'users'"

    field_edges = {
        (edge.source_id, edge.target_id, edge.relation_type) for edge in result.edges
    }
    assert (
        "src/backend/models.py::model::UserCreate",
        "src/backend/models.py::field::UserCreate.name",
        "has_field",
    ) in field_edges
    assert (
        "src/backend/models.py::class::UserService",
        "src/backend/models.py::field::UserService.cache_name",
        "has_field",
    ) in field_edges
    assert not [edge for edge in result.edges if edge.relation_type == "inherits"]


def test_python_parser_extracts_api_endpoint_function_and_local_import_only() -> None:
    result = parse_fixture("src/backend/routes.py")
    nodes = nodes_by_id(result)

    function = nodes["src/backend/routes.py::function::get_user"]
    assert function.signature == "def get_user(user_id: str) -> UserCreate"
    assert function.metadata == {
        "params": ["user_id: str"],
        "return_type": "UserCreate",
        "is_async": False,
    }

    endpoint = nodes["src/backend/routes.py::api_endpoint::GET /users/{user_id}"]
    assert endpoint.name == "GET /users/{user_id}"
    assert endpoint.qualified_name == "GET /users/{user_id}"
    assert endpoint.signature == "GET /users/{user_id} -> UserCreate"
    assert endpoint.metadata == {
        "http_method": "GET",
        "path": "/users/{user_id}",
        "handler_name": "get_user",
        "response_model": "UserCreate",
        "decorator_text": 'router.get("/users/{user_id}", response_model=UserCreate)',
    }

    import_nodes = [node for node in result.nodes if node.type == "import"]
    assert [node.id for node in import_nodes] == [
        "src/backend/routes.py::import::import:2"
    ]
    assert import_nodes[0].name == "from .models import UserCreate"
    assert import_nodes[0].metadata == {
        "module": ".models",
        "names": ["UserCreate"],
        "is_external": False,
    }


def test_python_parser_reports_syntax_errors_without_raising(tmp_path: Path) -> None:
    project_root = tmp_path
    broken = project_root / "src" / "broken.py"
    broken.parent.mkdir(parents=True)
    broken.write_text("def broken(:\n", encoding="utf-8")

    result = PythonParser().parse_file(broken, project_root)

    assert result.nodes == []
    assert result.edges == []
    assert result.errors[0].file_path == "src/broken.py"
    assert "invalid syntax" in result.errors[0].message


def test_python_parser_keeps_first_duplicate_node_id_and_records_error(tmp_path: Path) -> None:
    project_root = tmp_path
    source = project_root / "src" / "dup.py"
    source.parent.mkdir(parents=True)
    source.write_text(
        """
def duplicate():
    return 1

def duplicate():
    return 2
""".strip(),
        encoding="utf-8",
    )

    result = PythonParser().parse_file(source, project_root)

    assert [node.id for node in result.nodes] == ["src/dup.py::function::duplicate"]
    assert "Duplicate node id: src/dup.py::function::duplicate" in result.errors[0].message
