from pathlib import Path

from linggong_mvp.models import ParseResult


class BaseParser:
    language: str
    extensions: tuple[str, ...]

    def parse_file(self, file_path: Path, project_root: Path) -> ParseResult:
        raise NotImplementedError
