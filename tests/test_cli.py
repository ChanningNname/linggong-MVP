import json
from pathlib import Path

from click.testing import CliRunner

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
