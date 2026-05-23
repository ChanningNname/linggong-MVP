from dataclasses import dataclass, field
from typing import Any, Literal

Language = Literal["python", "typescript"]
NodeType = Literal[
    "class",
    "function",
    "method",
    "field",
    "model",
    "enum",
    "api_endpoint",
    "interface",
    "type_alias",
    "component",
    "hook",
    "import",
]
RelationType = Literal["has_field", "inherits"]


@dataclass(frozen=True)
class CodeNode:
    id: str
    type: NodeType
    name: str
    file_path: str
    language: Language
    line_start: int | None = None
    line_end: int | None = None
    qualified_name: str | None = None
    signature: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CodeEdge:
    source_id: str
    target_id: str
    relation_type: RelationType
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ParseError:
    file_path: str
    message: str
    line_number: int | None = None


@dataclass(frozen=True)
class ParseResult:
    nodes: list[CodeNode]
    edges: list[CodeEdge]
    errors: list[ParseError]
