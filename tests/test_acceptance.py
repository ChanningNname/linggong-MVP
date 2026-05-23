from pathlib import Path
from shutil import copytree, ignore_patterns

from linggong_mvp.initializer import init_project
from linggong_mvp.sync import sync_codebase
from linggong_mvp.tools import get_entity_detail_tool, search_code_tool


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "sample_project"


def test_acceptance_search_finds_required_entities_and_missing_name() -> None:
    sync_result = sync_codebase(FIXTURE_ROOT)
    assert sync_result["ok"] is True

    expectations = [
        ("UserCreate", "model"),
        ("UserState", "enum"),
        ("ReviewStatus", "enum"),
        ("UserDTO", "interface"),
        ("UserCard", "component"),
        ("useUser", "hook"),
        ("fetchUser", "function"),
        ("GET", "api_endpoint"),
    ]
    for name, expected_type in expectations:
        result = search_code_tool({"name": name}, FIXTURE_ROOT)
        assert result["ok"] is True
        assert any(item["type"] == expected_type for item in result["items"])
        assert all(
            {"id", "type", "name", "file_path"}.issubset(item)
            for item in result["items"]
        )

    missing = search_code_tool({"name": "completely_nonexistent_field_xyz"}, FIXTURE_ROOT)
    assert missing["ok"] is True
    assert missing["count"] == 0
    assert missing["items"] == []


def test_acceptance_details_cover_fields_signatures_relations_and_missing_entity() -> None:
    sync_result = sync_codebase(FIXTURE_ROOT)
    assert sync_result["ok"] is True

    model = get_entity_detail_tool(
        {"entity_id": "src/backend/models.py::model::UserCreate"},
        FIXTURE_ROOT,
    )
    assert model["ok"] is True
    assert model["entity"]["file_path"] == "src/backend/models.py"
    assert model["entity"]["line_start"] is not None
    assert model["entity"]["signature"] == "class UserCreate(BaseModel)"
    assert _field_by_name(model["fields"], "name") == {
        "id": "src/backend/models.py::field::UserCreate.name",
        "name": "name",
        "type_hint": "str",
        "required": True,
        "default": None,
    }
    age = _field_by_name(model["fields"], "age")
    assert age["type_hint"] == "int | None"
    assert age["required"] is False
    assert age["default"] == "None"
    relation_targets = {
        relation["target"]["name"]
        for relation in model["relations"]["outgoing"]
        if relation["relation_type"] == "has_field"
    }
    assert {"name", "age"}.issubset(relation_targets)

    interface = get_entity_detail_tool(
        {"entity_id": "src/frontend/types.ts::interface::UserDTO"},
        FIXTURE_ROOT,
    )
    assert interface["ok"] is True
    assert _field_by_name(interface["fields"], "id")["required"] is True
    assert _field_by_name(interface["fields"], "name")["required"] is False

    function = get_entity_detail_tool(
        {"entity_id": "src/frontend/api.ts::function::fetchUser"},
        FIXTURE_ROOT,
    )
    assert function["ok"] is True
    assert function["entity"]["signature"] == (
        "function fetchUser(id: string) -> Promise<UserDTO>"
    )

    missing = get_entity_detail_tool(
        {"entity_id": "fake/path.py::function::ghost"},
        FIXTURE_ROOT,
    )
    assert missing == {
        "ok": False,
        "error": {
            "code": "ENTITY_NOT_FOUND",
            "message": "Entity not found: fake/path.py::function::ghost",
        },
    }


def test_acceptance_resync_reflects_source_changes(tmp_path: Path) -> None:
    project_root = tmp_path / "sample_project"
    copytree(
        FIXTURE_ROOT,
        project_root,
        ignore=ignore_patterns("knowledge.db"),
    )

    before = sync_codebase(project_root)
    assert before["ok"] is True
    models_path = project_root / "src" / "backend" / "models.py"
    models_path.write_text(
        models_path.read_text(encoding="utf-8").replace(
            "    age: int | None = None\n",
            '    age: int | None = None\n    email: str = "test@example.com"\n',
        ),
        encoding="utf-8",
    )

    after = sync_codebase(project_root)
    assert after["ok"] is True
    assert after["stats"]["nodes_count"] >= before["stats"]["nodes_count"] + 1

    detail = get_entity_detail_tool(
        {"entity_id": "src/backend/models.py::model::UserCreate"},
        project_root,
    )
    email = _field_by_name(detail["fields"], "email")
    assert email["type_hint"] == "str"
    assert email["default"] in {"'test@example.com'", '"test@example.com"'}


def test_acceptance_init_project_templates_have_required_content(tmp_path: Path) -> None:
    result = init_project(tmp_path)

    assert result["ok"] is True
    expected_files = [
        "CLAUDE.md",
        ".claude/rules/linggongMVP-core.md",
        ".claude/rules/project-context.md",
        ".linggongMVP/config.yaml",
        ".linggongMVP/prompts/role-implementer.md",
        ".linggongMVP/prompts/role-reviewer.md",
        ".linggongMVP/prompts/phase-context.md",
        ".linggongMVP/prompts/git-policy.md",
    ]
    for relative_path in expected_files:
        assert (tmp_path / relative_path).is_file()
        assert (tmp_path / relative_path).read_text(encoding="utf-8").strip()

    claude_lines = [
        line
        for line in (tmp_path / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert claude_lines == [
        "# Project Instructions",
        "@.claude/rules/linggongMVP-core.md",
        "@.claude/rules/project-context.md",
    ]

    core_rules = (tmp_path / ".claude/rules/linggongMVP-core.md").read_text(
        encoding="utf-8"
    )
    assert "search_code" in core_rules
    assert "do not assume" in core_rules
    assert "sync_codebase" in core_rules
    assert "block" not in core_rules.lower()

    role_implementer = (
        tmp_path / ".linggongMVP/prompts/role-implementer.md"
    ).read_text(encoding="utf-8")
    assert "search_code" in role_implementer
    assert "get_entity_detail" in role_implementer
    assert "do not guess" in role_implementer

    role_reviewer = (tmp_path / ".linggongMVP/prompts/role-reviewer.md").read_text(
        encoding="utf-8"
    )
    assert "search_code" in role_reviewer
    assert "get_entity_detail" in role_reviewer
    assert "linggongMVP" in role_reviewer

    phase_context = (tmp_path / ".linggongMVP/prompts/phase-context.md").read_text(
        encoding="utf-8"
    )
    assert all(
        section in phase_context
        for section in ["Task:", "Must follow:", "Do not do:", "Verification:"]
    )

    git_policy = (tmp_path / ".linggongMVP/prompts/git-policy.md").read_text(
        encoding="utf-8"
    )
    assert "Do not commit unless the user explicitly asks." in git_policy
    assert "Before any commit" in git_policy


def _field_by_name(fields: list[dict], name: str) -> dict:
    return next(field for field in fields if field["name"] == name)
