import json
from pathlib import Path

import click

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


if __name__ == "__main__":
    main()
