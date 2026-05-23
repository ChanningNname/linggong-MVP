from pathlib import Path

from linggong_mvp.parser.typescript_parser import TypeScriptParser


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "sample_project"


def parse_fixture(relative_path: str):
    parser = TypeScriptParser()
    return parser.parse_file(FIXTURE_ROOT / relative_path, FIXTURE_ROOT)


def nodes_by_id(result):
    return {node.id: node for node in result.nodes}


def test_typescript_parser_extracts_interface_type_alias_enum_and_fields() -> None:
    result = parse_fixture("src/frontend/types.ts")
    nodes = nodes_by_id(result)

    user = nodes["src/frontend/types.ts::interface::UserDTO"]
    assert user.type == "interface"
    assert user.metadata == {"bases": ["EntityBase"]}
    assert user.signature == "interface UserDTO"

    id_field = nodes["src/frontend/types.ts::field::UserDTO.id"]
    assert id_field.metadata == {
        "owner_id": "src/frontend/types.ts::interface::UserDTO",
        "owner_name": "UserDTO",
        "type_hint": "string",
        "required": True,
        "default": None,
    }

    name_field = nodes["src/frontend/types.ts::field::UserDTO.name"]
    assert name_field.metadata["type_hint"] == "string"
    assert name_field.metadata["required"] is False

    payload = nodes["src/frontend/types.ts::type_alias::UserPayload"]
    assert payload.signature == "type UserPayload = ..."
    assert nodes["src/frontend/types.ts::field::UserPayload.id"].metadata[
        "required"
    ] is True
    assert nodes["src/frontend/types.ts::field::UserPayload.name"].metadata[
        "required"
    ] is False

    status = nodes["src/frontend/types.ts::type_alias::UserStatus"]
    assert status.metadata == {}
    assert not [node for node in result.nodes if node.qualified_name == "UserStatus.active"]

    enum = nodes["src/frontend/types.ts::enum::ReviewStatus"]
    assert enum.metadata == {"values": ["pending", "approved"]}
    assert enum.signature == "enum ReviewStatus = pending | approved"

    field_edges = {
        (edge.source_id, edge.target_id, edge.relation_type) for edge in result.edges
    }
    assert (
        "src/frontend/types.ts::interface::UserDTO",
        "src/frontend/types.ts::field::UserDTO.name",
        "has_field",
    ) in field_edges
    assert not [edge for edge in result.edges if edge.relation_type == "inherits"]


def test_typescript_parser_extracts_function_arrow_function_and_local_import_only() -> None:
    result = parse_fixture("src/frontend/api.ts")
    nodes = nodes_by_id(result)

    fetch_user = nodes["src/frontend/api.ts::function::fetchUser"]
    assert fetch_user.metadata == {
        "params": ["id: string"],
        "return_type": "Promise<UserDTO>",
        "is_async": True,
    }
    assert fetch_user.signature == "function fetchUser(id: string) -> Promise<UserDTO>"

    format_user = nodes["src/frontend/api.ts::function::formatUser"]
    assert format_user.metadata == {
        "params": ["user: UserDTO"],
        "return_type": "string",
        "is_async": False,
    }

    import_nodes = [node for node in result.nodes if node.type == "import"]
    assert [node.id for node in import_nodes] == ["src/frontend/api.ts::import::import:1"]
    assert import_nodes[0].name == 'import type { UserDTO } from "./types"'
    assert import_nodes[0].qualified_name == "./types:UserDTO"
    assert import_nodes[0].metadata == {
        "module": "./types",
        "names": ["UserDTO"],
        "is_external": False,
    }


def test_typescript_parser_extracts_tsx_components_and_hooks() -> None:
    result = parse_fixture("src/frontend/UserCard.tsx")
    nodes = nodes_by_id(result)

    component = nodes["src/frontend/UserCard.tsx::component::UserCard"]
    assert component.metadata == {
        "params": ["props: { user: UserDTO }"],
        "return_type": None,
        "is_async": False,
    }
    assert component.signature == "function UserCard(props: { user: UserDTO })"

    inline = nodes["src/frontend/UserCard.tsx::component::InlineCard"]
    assert inline.metadata["params"] == ["props: { user: UserDTO }"]

    hook = nodes["src/frontend/UserCard.tsx::hook::useUser"]
    assert hook.metadata == {
        "params": ["id: string"],
        "return_type": None,
        "is_async": False,
    }
    assert hook.signature == "function useUser(id: string)"

    import_nodes = [node for node in result.nodes if node.type == "import"]
    assert [node.id for node in import_nodes] == [
        "src/frontend/UserCard.tsx::import::import:1"
    ]


def test_typescript_parser_reports_syntax_errors_without_raising(tmp_path: Path) -> None:
    project_root = tmp_path
    broken = project_root / "src" / "broken.ts"
    broken.parent.mkdir(parents=True)
    broken.write_text("export interface Broken { id: }", encoding="utf-8")

    result = TypeScriptParser().parse_file(broken, project_root)

    assert result.errors
    assert result.errors[0].file_path == "src/broken.ts"
