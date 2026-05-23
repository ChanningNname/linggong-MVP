from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Any

from linggong_mvp.config import ConfigError, resolve_project_root


TEMPLATE_FILES = {
    "CLAUDE.md": ("templates", "CLAUDE.md"),
    ".claude/rules/linggongMVP-core.md": (
        "templates",
        "rules",
        "linggongMVP-core.md",
    ),
    ".claude/rules/project-context.md": (
        "templates",
        "rules",
        "project-context.md",
    ),
    ".linggongMVP/config.yaml": ("templates", "config.yaml"),
    ".linggongMVP/prompts/role-implementer.md": (
        "templates",
        "prompts",
        "role-implementer.md",
    ),
    ".linggongMVP/prompts/role-reviewer.md": (
        "templates",
        "prompts",
        "role-reviewer.md",
    ),
    ".linggongMVP/prompts/phase-context.md": (
        "templates",
        "prompts",
        "phase-context.md",
    ),
    ".linggongMVP/prompts/git-policy.md": (
        "templates",
        "prompts",
        "git-policy.md",
    ),
}


def init_project(project_root: Path) -> dict[str, Any]:
    try:
        root = resolve_project_root(project_root)
        created: list[str] = []
        existing: list[str] = []

        for relative_path, resource_path in TEMPLATE_FILES.items():
            target_path = root / relative_path
            if target_path.exists():
                existing.append(relative_path)
                continue
            target_path.parent.mkdir(parents=True, exist_ok=True)
            content = _read_template(resource_path)
            target_path.write_text(content, encoding="utf-8")
            created.append(relative_path)

        notes: list[str] = []
        if "CLAUDE.md" in existing:
            notes.append(
                "Manual action: add @.claude/rules/linggongMVP-core.md and "
                "@.claude/rules/project-context.md to the existing CLAUDE.md."
            )

        return {
            "ok": True,
            "project_root": str(root),
            "created": created,
            "existing": existing,
            "notes": notes,
        }
    except (ConfigError, OSError) as exc:
        return {
            "ok": False,
            "error": {
                "code": "INIT_FAILED",
                "message": str(exc),
            },
        }


def _read_template(resource_path: tuple[str, ...]) -> str:
    return resources.files("linggong_mvp").joinpath(*resource_path).read_text(
        encoding="utf-8"
    )
