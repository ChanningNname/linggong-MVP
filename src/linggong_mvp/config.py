from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Raised when a target project configuration cannot be loaded."""


@dataclass(frozen=True)
class ProjectConfig:
    project_root: Path
    config_path: Path
    include: list[str]
    exclude: list[str]
    db_path: Path


def resolve_project_root(project_root: str | Path | None) -> Path:
    root = Path.cwd() if project_root is None else Path(project_root)
    resolved = root.expanduser().resolve()
    if not resolved.exists():
        raise ConfigError(f"Project root does not exist: {resolved}")
    if not resolved.is_dir():
        raise ConfigError(f"Project root is not a directory: {resolved}")
    return resolved


def load_project_config(project_root: Path) -> ProjectConfig:
    root = resolve_project_root(project_root)
    config_path = root / ".linggongMVP" / "config.yaml"
    if not config_path.exists():
        raise ConfigError(
            f"Missing target project config: .linggongMVP/config.yaml ({config_path})"
        )

    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML config: {config_path}: {exc}") from exc

    parse_config = _read_mapping(raw, "parse")
    storage_config = _read_mapping(raw, "storage")
    include = _read_string_list(parse_config.get("include"), "parse.include")
    exclude = _read_string_list(parse_config.get("exclude"), "parse.exclude")
    db_path_value = storage_config.get("db_path")
    if not isinstance(db_path_value, str) or not db_path_value:
        raise ConfigError("storage.db_path must be a non-empty string")

    return ProjectConfig(
        project_root=root,
        config_path=config_path,
        include=include,
        exclude=exclude,
        db_path=(root / db_path_value).resolve(),
    )


def iter_source_files(config: ProjectConfig) -> list[Path]:
    candidates: set[Path] = set()
    for pattern in config.include:
        for path in config.project_root.glob(pattern):
            if path.is_file() and path.suffix in {".py", ".ts", ".tsx"}:
                candidates.add(path.resolve())

    filtered = [
        path
        for path in candidates
        if not _is_excluded(path.relative_to(config.project_root).as_posix(), config.exclude)
    ]
    return sorted(filtered, key=lambda path: path.relative_to(config.project_root).as_posix())


def _read_mapping(raw: dict[str, Any], key: str) -> dict[str, Any]:
    value = raw.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"{key} must be a mapping")
    return value


def _read_string_list(value: Any, key: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ConfigError(f"{key} must be a list of strings")
    return list(value)


def _is_excluded(relative_path: str, patterns: list[str]) -> bool:
    return any(fnmatch(relative_path, pattern) for pattern in patterns)
