from pathlib import Path

import pytest

from linggong_mvp.config import (
    ConfigError,
    iter_source_files,
    load_project_config,
    resolve_project_root,
)


def write_config(project_root: Path) -> None:
    config_dir = project_root / ".linggongMVP"
    config_dir.mkdir(parents=True)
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
    - "**/*.test.ts"
    - "**/test_*.py"
    - "**/node_modules/**"
storage:
  db_path: ".linggongMVP/knowledge.db"
""".strip(),
        encoding="utf-8",
    )


def test_resolve_project_root_returns_absolute_existing_path(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()

    resolved = resolve_project_root(project_root)

    assert resolved == project_root.resolve()


def test_resolve_project_root_rejects_missing_path(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="Project root does not exist"):
        resolve_project_root(tmp_path / "missing")


def test_load_project_config_reads_paths_relative_to_project_root(tmp_path: Path) -> None:
    write_config(tmp_path)

    config = load_project_config(tmp_path)

    assert config.project_root == tmp_path.resolve()
    assert config.config_path == tmp_path / ".linggongMVP" / "config.yaml"
    assert config.include == ["src/**/*.py", "src/**/*.ts", "src/**/*.tsx"]
    assert config.exclude == ["**/*.test.ts", "**/test_*.py", "**/node_modules/**"]
    assert config.db_path == tmp_path / ".linggongMVP" / "knowledge.db"


def test_load_project_config_requires_config_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match=".linggongMVP/config.yaml"):
        load_project_config(tmp_path)


def test_iter_source_files_applies_include_exclude_and_stable_sort(tmp_path: Path) -> None:
    write_config(tmp_path)
    for relative_path in [
        "src/zeta.tsx",
        "src/alpha.py",
        "src/beta.ts",
        "src/beta.test.ts",
        "src/test_helper.py",
        "src/node_modules/ignored.ts",
        "README.md",
    ]:
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")

    files = iter_source_files(load_project_config(tmp_path))

    assert [path.relative_to(tmp_path).as_posix() for path in files] == [
        "src/alpha.py",
        "src/beta.ts",
        "src/zeta.tsx",
    ]


def test_iter_source_files_returns_empty_list_when_no_include_matches(tmp_path: Path) -> None:
    write_config(tmp_path)

    assert iter_source_files(load_project_config(tmp_path)) == []
