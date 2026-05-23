import json
from pathlib import Path

from click.testing import CliRunner

import linggong_mvp.__main__ as cli_module
from linggong_mvp.__main__ import main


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
  exclude:
    - "**/test_*.py"
storage:
  db_path: ".linggongMVP/knowledge.db"
""".strip(),
        encoding="utf-8",
    )


def test_sync_command_outputs_json_and_creates_database(tmp_path: Path) -> None:
    write_empty_project_config(tmp_path)
    runner = CliRunner()

    result = runner.invoke(main, ["sync", "--project-root", str(tmp_path)])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["ok"] is True
    assert payload["stats"]["files_scanned"] == 0
    assert (tmp_path / ".linggongMVP" / "knowledge.db").exists()


def test_help_lists_all_public_commands() -> None:
    runner = CliRunner()

    result = runner.invoke(main, ["--help"])

    assert result.exit_code == 0
    assert "init-project" in result.output
    assert "serve" in result.output
    assert "sync" in result.output


def test_init_project_command_writes_templates_without_overwriting(
    tmp_path: Path,
) -> None:
    existing_claude = tmp_path / "CLAUDE.md"
    existing_claude.write_text("custom project instructions\n", encoding="utf-8")
    runner = CliRunner()

    result = runner.invoke(main, ["init-project", "--project-root", str(tmp_path)])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["ok"] is True
    assert "CLAUDE.md" in payload["existing"]
    assert "CLAUDE.md" not in payload["created"]
    assert existing_claude.read_text(encoding="utf-8") == "custom project instructions\n"

    expected_created = {
        ".claude/rules/linggongMVP-core.md",
        ".claude/rules/project-context.md",
        ".linggongMVP/config.yaml",
        ".linggongMVP/prompts/role-implementer.md",
        ".linggongMVP/prompts/role-reviewer.md",
        ".linggongMVP/prompts/phase-context.md",
        ".linggongMVP/prompts/git-policy.md",
    }
    assert expected_created.issubset(set(payload["created"]))
    assert "manual" in payload["notes"][0].lower()

    core_rules = (
        tmp_path / ".claude" / "rules" / "linggongMVP-core.md"
    ).read_text(encoding="utf-8")
    assert "search_code" in core_rules
    assert "get_entity_detail" in core_rules
    assert "sync_codebase" in core_rules
    assert "do not assume" in core_rules


def test_serve_command_delegates_to_mcp_server(tmp_path: Path, monkeypatch) -> None:
    called = {}

    def fake_serve(project_root: Path) -> None:
        called["project_root"] = project_root

    monkeypatch.setattr(cli_module, "serve_mcp", fake_serve, raising=False)
    runner = CliRunner()

    result = runner.invoke(main, ["serve", "--project-root", str(tmp_path)])

    assert result.exit_code == 0
    assert called == {"project_root": tmp_path}
