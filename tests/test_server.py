import json
from pathlib import Path

from linggong_mvp.sync import sync_codebase


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "sample_project"


class FakeMCP:
    def __init__(self, name: str):
        self.name = name
        self.tools = {}
        self.run_calls = []

    def tool(self, name: str | None = None, description: str | None = None):
        def decorator(func):
            self.tools[name or func.__name__] = {
                "description": description,
                "func": func,
            }
            return func

        return decorator

    def run(self, transport: str = "stdio") -> None:
        self.run_calls.append(transport)


def test_create_server_registers_three_json_serializable_tools() -> None:
    sync_result = sync_codebase(FIXTURE_ROOT)
    assert sync_result["ok"] is True

    from linggong_mvp.server import create_server

    server = create_server(FIXTURE_ROOT, mcp_factory=FakeMCP)

    assert server.name == "linggongMVP"
    assert set(server.tools) == {
        "search_code",
        "get_entity_detail",
        "sync_codebase",
    }

    search_result = server.tools["search_code"]["func"](name="UserDTO")
    detail_result = server.tools["get_entity_detail"]["func"](
        entity_id="src/frontend/types.ts::interface::UserDTO",
        include_relations=False,
    )
    sync_tool_result = server.tools["sync_codebase"]["func"]()

    for result in [search_result, detail_result, sync_tool_result]:
        assert result["ok"] is True
        json.dumps(result, ensure_ascii=False)


def test_resolve_server_project_root_prefers_cli_then_env_then_cwd(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from linggong_mvp.server import resolve_server_project_root

    cli_root = tmp_path / "cli"
    env_root = tmp_path / "env"
    cwd_root = tmp_path / "cwd"
    cli_root.mkdir()
    env_root.mkdir()
    cwd_root.mkdir()

    monkeypatch.setenv("LINGGONG_MVP_PROJECT_ROOT", str(env_root))
    monkeypatch.chdir(cwd_root)

    assert resolve_server_project_root(cli_root) == cli_root.resolve()
    assert resolve_server_project_root(None) == env_root.resolve()

    monkeypatch.delenv("LINGGONG_MVP_PROJECT_ROOT")
    assert resolve_server_project_root(None) == cwd_root.resolve()


def test_serve_runs_server_over_stdio(tmp_path: Path) -> None:
    from linggong_mvp.server import serve

    server = serve(tmp_path, mcp_factory=FakeMCP)

    assert server.run_calls == ["stdio"]
