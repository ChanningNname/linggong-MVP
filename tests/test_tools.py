import json
from pathlib import Path

from linggong_mvp.sync import sync_codebase
from linggong_mvp.tools import (
    get_entity_detail_tool,
    search_code_tool,
    sync_codebase_tool,
)


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "sample_project"


def test_search_code_returns_python_model_after_sync() -> None:
    sync_result = sync_codebase(FIXTURE_ROOT)
    assert sync_result["ok"] is True

    result = search_code_tool({"name": "UserCreate"}, FIXTURE_ROOT)

    assert result["ok"] is True
    assert any(
        item["id"] == "src/backend/models.py::model::UserCreate"
        and item["type"] == "model"
        for item in result["items"]
    )


def test_search_code_returns_typescript_interface_and_component_after_sync() -> None:
    sync_result = sync_codebase(FIXTURE_ROOT)
    assert sync_result["ok"] is True

    user_result = search_code_tool({"name": "UserDTO"}, FIXTURE_ROOT)
    card_result = search_code_tool({"name": "UserCard"}, FIXTURE_ROOT)

    assert any(
        item["id"] == "src/frontend/types.ts::interface::UserDTO"
        and item["type"] == "interface"
        for item in user_result["items"]
    )
    assert any(
        item["id"] == "src/frontend/UserCard.tsx::component::UserCard"
        and item["type"] == "component"
        for item in card_result["items"]
    )


def test_get_entity_detail_returns_model_fields_after_sync() -> None:
    sync_result = sync_codebase(FIXTURE_ROOT)
    assert sync_result["ok"] is True

    result = get_entity_detail_tool(
        {"entity_id": "src/backend/models.py::model::UserCreate"},
        FIXTURE_ROOT,
    )

    assert result["ok"] is True
    assert result["entity"]["name"] == "UserCreate"
    assert result["fields"] == [
        {
            "id": "src/backend/models.py::field::UserCreate.name",
            "name": "name",
            "type_hint": "str",
            "required": True,
            "default": None,
        },
        {
            "id": "src/backend/models.py::field::UserCreate.age",
            "name": "age",
            "type_hint": "int | None",
            "required": False,
            "default": "None",
        },
    ]
    assert result["relations"]["outgoing"]


def test_get_entity_detail_can_omit_relations_after_sync() -> None:
    sync_result = sync_codebase(FIXTURE_ROOT)
    assert sync_result["ok"] is True

    result = get_entity_detail_tool(
        {
            "entity_id": "src/backend/models.py::model::UserCreate",
            "include_relations": False,
        },
        FIXTURE_ROOT,
    )

    assert result["ok"] is True
    assert result["relations"] == {"outgoing": [], "incoming": []}


def test_search_code_validates_type_argument() -> None:
    result = search_code_tool({"type": "not_a_type"}, FIXTURE_ROOT)

    assert result == {
        "ok": False,
        "error": {
            "code": "INVALID_ARGUMENT",
            "message": "type must be one of the supported node types.",
        },
    }


def test_search_code_validates_limit_range() -> None:
    assert search_code_tool({"limit": 201}, FIXTURE_ROOT) == {
        "ok": False,
        "error": {
            "code": "INVALID_ARGUMENT",
            "message": "limit must be between 0 and 200.",
        },
    }


def test_search_code_validates_optional_string_filters_after_sync() -> None:
    sync_result = sync_codebase(FIXTURE_ROOT)
    assert sync_result["ok"] is True

    assert search_code_tool({"name": 123}, FIXTURE_ROOT) == {
        "ok": False,
        "error": {
            "code": "INVALID_ARGUMENT",
            "message": "name must be a string or null.",
        },
    }
    assert search_code_tool({"file_path": ["src"]}, FIXTURE_ROOT) == {
        "ok": False,
        "error": {
            "code": "INVALID_ARGUMENT",
            "message": "file_path must be a string or null.",
        },
    }


def test_sync_codebase_tool_rejects_arguments() -> None:
    result = sync_codebase_tool({"unexpected": True}, FIXTURE_ROOT)

    assert result == {
        "ok": False,
        "error": {
            "code": "INVALID_ARGUMENT",
            "message": "sync_codebase does not accept arguments.",
        },
    }


def test_tools_return_json_serializable_results_after_sync() -> None:
    sync_result = sync_codebase_tool({}, FIXTURE_ROOT)
    assert sync_result["ok"] is True

    results = [
        sync_result,
        search_code_tool({"name": "UserDTO"}, FIXTURE_ROOT),
        get_entity_detail_tool(
            {
                "entity_id": "src/frontend/types.ts::interface::UserDTO",
                "include_relations": False,
            },
            FIXTURE_ROOT,
        ),
    ]

    for result in results:
        json.dumps(result, ensure_ascii=False)
