import json
from pathlib import Path

import click

from linggong_mvp.initializer import init_project
from linggong_mvp.server import serve as serve_mcp
from linggong_mvp.sync import sync_codebase


@click.group()
def main() -> None:
    """linggongMVP command line interface."""


@main.command()
@click.option(
    "--project-root",
    required=True,
    type=click.Path(path_type=Path),
    help="Target project root.",
)
def sync(project_root: Path) -> None:
    result = sync_codebase(project_root)
    click.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("ok"):
        raise click.exceptions.Exit(1)


@main.command("init-project")
@click.option(
    "--project-root",
    required=True,
    type=click.Path(path_type=Path),
    help="Target project root.",
)
def init_project_command(project_root: Path) -> None:
    result = init_project(project_root)
    click.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("ok"):
        raise click.exceptions.Exit(1)


@main.command("serve", hidden=True)
@click.option(
    "--project-root",
    required=False,
    type=click.Path(path_type=Path),
    help="Target project root. Defaults to LINGGONG_MVP_PROJECT_ROOT or cwd.",
)
def serve_command(project_root: Path | None) -> None:
    serve_mcp(project_root)


if __name__ == "__main__":
    main()
