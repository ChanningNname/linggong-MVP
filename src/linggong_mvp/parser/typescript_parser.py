from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from tree_sitter import Language, Node, Parser
import tree_sitter_typescript as ts_languages

from linggong_mvp.models import CodeEdge, CodeNode, ParseError, ParseResult
from linggong_mvp.parser.base import BaseParser


class TypeScriptParser(BaseParser):
    language = "typescript"
    extensions = (".ts", ".tsx")

    def parse_file(self, file_path: Path, project_root: Path) -> ParseResult:
        relative_path = _relative_posix(file_path, project_root)
        try:
            source = file_path.read_text(encoding="utf-8")
        except OSError as exc:
            return ParseResult(
                nodes=[],
                edges=[],
                errors=[ParseError(file_path=relative_path, message=str(exc))],
            )

        parser = _parser_for_suffix(file_path.suffix)
        tree = parser.parse(source.encode("utf-8"))
        context = _ParseContext(
            file_path=relative_path,
            project_root=project_root.resolve(),
            current_file=file_path.resolve(),
            source=source,
        )
        if tree.root_node.has_error:
            context.errors.append(
                ParseError(
                    file_path=relative_path,
                    message="tree-sitter reported syntax errors",
                    line_number=tree.root_node.start_point.row + 1,
                )
            )
        for statement in _top_level_statements(tree.root_node):
            if statement.type == "import_statement":
                context.add_import(statement)
            elif statement.type == "interface_declaration":
                context.add_interface(statement)
            elif statement.type == "type_alias_declaration":
                context.add_type_alias(statement)
            elif statement.type == "enum_declaration":
                context.add_enum(statement)
            elif statement.type == "function_declaration":
                context.add_function_declaration(statement)
            elif statement.type in {"lexical_declaration", "variable_declaration"}:
                context.add_variable_declaration(statement)
        return ParseResult(nodes=context.nodes, edges=context.edges, errors=context.errors)


class _ParseContext:
    def __init__(self, file_path: str, project_root: Path, current_file: Path, source: str):
        self.file_path = file_path
        self.project_root = project_root
        self.current_file = current_file
        self.source = source
        self.source_bytes = source.encode("utf-8")
        self.nodes: list[CodeNode] = []
        self.edges: list[CodeEdge] = []
        self.errors: list[ParseError] = []
        self._seen_ids: set[str] = set()

    def add_import(self, node: Node) -> None:
        module_node = _first_child(node, "string")
        if module_node is None:
            return
        module = _strip_quotes(_text(module_node, self.source_bytes))
        if not _is_local_ts_import(module, self.current_file, self.project_root):
            return
        names = _import_names(node, self.source_bytes)
        import_text = _text(node, self.source_bytes)
        import_node = CodeNode(
            id=_node_id(self.file_path, "import", f"import:{_line_start(node)}"),
            type="import",
            name=import_text,
            qualified_name=f"{module}:{','.join(names)}",
            file_path=self.file_path,
            language="typescript",
            line_start=_line_start(node),
            line_end=_line_end(node),
            signature=import_text,
            metadata={"module": module, "names": names, "is_external": False},
        )
        self._add_node(import_node)

    def add_interface(self, node: Node) -> None:
        name = _identifier_text(node, self.source_bytes, {"type_identifier", "identifier"})
        if name is None:
            return
        bases = _interface_bases(node, self.source_bytes)
        owner_id = _node_id(self.file_path, "interface", name)
        owner = CodeNode(
            id=owner_id,
            type="interface",
            name=name,
            qualified_name=name,
            file_path=self.file_path,
            language="typescript",
            line_start=_line_start(node),
            line_end=_line_end(node),
            signature=f"interface {name}",
            metadata={"bases": bases},
        )
        self._add_node(owner)
        body = _first_child(node, "interface_body")
        if body is not None:
            self._add_property_fields(body, name, owner_id)

    def add_type_alias(self, node: Node) -> None:
        name = _identifier_text(node, self.source_bytes, {"type_identifier", "identifier"})
        if name is None:
            return
        owner_id = _node_id(self.file_path, "type_alias", name)
        owner = CodeNode(
            id=owner_id,
            type="type_alias",
            name=name,
            qualified_name=name,
            file_path=self.file_path,
            language="typescript",
            line_start=_line_start(node),
            line_end=_line_end(node),
            signature=f"type {name} = ...",
            metadata={},
        )
        self._add_node(owner)
        object_type = _first_child(node, "object_type")
        if object_type is not None:
            self._add_property_fields(object_type, name, owner_id)

    def add_enum(self, node: Node) -> None:
        name = _identifier_text(node, self.source_bytes, {"identifier", "type_identifier"})
        if name is None:
            return
        values = _enum_values(node, self.source_bytes)
        enum_node = CodeNode(
            id=_node_id(self.file_path, "enum", name),
            type="enum",
            name=name,
            qualified_name=name,
            file_path=self.file_path,
            language="typescript",
            line_start=_line_start(node),
            line_end=_line_end(node),
            signature=f"enum {name} = {' | '.join(values)}",
            metadata={"values": values},
        )
        self._add_node(enum_node)

    def add_function_declaration(self, node: Node) -> None:
        name = _identifier_text(node, self.source_bytes, {"identifier"})
        if name is None:
            return
        params = _function_params(node, self.source_bytes)
        return_type = _return_type(node, self.source_bytes)
        is_async = any(child.type == "async" for child in node.children)
        node_type = _callable_type(name)
        signature = _callable_signature(name, params, return_type, node_type)
        code_node = CodeNode(
            id=_node_id(self.file_path, node_type, name),
            type=node_type,
            name=name,
            qualified_name=name,
            file_path=self.file_path,
            language="typescript",
            line_start=_line_start(node),
            line_end=_line_end(node),
            signature=signature,
            metadata={"params": params, "return_type": return_type, "is_async": is_async},
        )
        self._add_node(code_node)

    def add_variable_declaration(self, node: Node) -> None:
        for declarator in _children_of_type(node, "variable_declarator"):
            name_node = _first_named_child(declarator)
            if name_node is None or name_node.type != "identifier":
                continue
            name = _text(name_node, self.source_bytes)
            arrow = _first_child(declarator, "arrow_function")
            if arrow is None:
                continue
            params = _function_params(arrow, self.source_bytes)
            return_type = _return_type(arrow, self.source_bytes)
            is_async = any(child.type == "async" for child in arrow.children)
            node_type = _callable_type(name)
            code_node = CodeNode(
                id=_node_id(self.file_path, node_type, name),
                type=node_type,
                name=name,
                qualified_name=name,
                file_path=self.file_path,
                language="typescript",
                line_start=_line_start(declarator),
                line_end=_line_end(declarator),
                signature=_callable_signature(name, params, return_type, node_type),
                metadata={
                    "params": params,
                    "return_type": return_type,
                    "is_async": is_async,
                },
            )
            self._add_node(code_node)

    def _add_property_fields(self, body: Node, owner_name: str, owner_id: str) -> None:
        for prop in _children_of_type(body, "property_signature"):
            name_node = _first_child(prop, "property_identifier") or _first_child(
                prop, "identifier"
            )
            if name_node is None:
                continue
            field_name = _text(name_node, self.source_bytes)
            type_node = _first_child(prop, "type_annotation")
            type_hint = _type_annotation_text(type_node, self.source_bytes)
            required = not any(child.type == "?" for child in prop.children)
            qualified_name = f"{owner_name}.{field_name}"
            field = CodeNode(
                id=_node_id(self.file_path, "field", qualified_name),
                type="field",
                name=field_name,
                qualified_name=qualified_name,
                file_path=self.file_path,
                language="typescript",
                line_start=_line_start(prop),
                line_end=_line_end(prop),
                signature=f"{field_name}: {type_hint}" if type_hint else field_name,
                metadata={
                    "owner_id": owner_id,
                    "owner_name": owner_name,
                    "type_hint": type_hint,
                    "required": required,
                    "default": None,
                },
            )
            if self._add_node(field):
                self.edges.append(CodeEdge(owner_id, field.id, "has_field"))

    def _add_node(self, node: CodeNode) -> bool:
        if node.id in self._seen_ids:
            self.errors.append(
                ParseError(
                    file_path=self.file_path,
                    message=f"Duplicate node id: {node.id}",
                    line_number=node.line_start,
                )
            )
            return False
        self._seen_ids.add(node.id)
        self.nodes.append(node)
        return True


def _parser_for_suffix(suffix: str) -> Parser:
    parser = Parser()
    language_fn = (
        ts_languages.language_tsx if suffix == ".tsx" else ts_languages.language_typescript
    )
    parser.language = Language(language_fn())
    return parser


def _top_level_statements(root: Node) -> list[Node]:
    statements: list[Node] = []
    for child in root.children:
        if child.type == "export_statement":
            exported = next((node for node in child.children if node.is_named), None)
            if exported is not None:
                statements.append(exported)
        else:
            statements.append(child)
    return statements


def _relative_posix(file_path: Path, project_root: Path) -> str:
    return file_path.resolve().relative_to(project_root.resolve()).as_posix()


def _node_id(file_path: str, node_type: str, qualified_name_or_name: str) -> str:
    return f"{file_path}::{node_type}::{qualified_name_or_name}"


def _text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8")


def _line_start(node: Node) -> int:
    return node.start_point.row + 1


def _line_end(node: Node) -> int:
    return node.end_point.row + 1


def _first_child(node: Node, node_type: str) -> Node | None:
    return next((child for child in node.children if child.type == node_type), None)


def _first_named_child(node: Node) -> Node | None:
    return next((child for child in node.children if child.is_named), None)


def _children_of_type(node: Node, node_type: str) -> list[Node]:
    return [child for child in node.children if child.type == node_type]


def _identifier_text(node: Node, source: bytes, node_types: set[str]) -> str | None:
    for child in node.children:
        if child.type in node_types:
            return _text(child, source)
    return None


def _interface_bases(node: Node, source: bytes) -> list[str]:
    extends = _first_child(node, "extends_type_clause")
    if extends is None:
        return []
    return [
        _text(child, source)
        for child in extends.children
        if child.type in {"type_identifier", "identifier"}
    ]


def _enum_values(node: Node, source: bytes) -> list[str]:
    body = _first_child(node, "enum_body")
    if body is None:
        return []
    values: list[str] = []
    for child in body.children:
        if child.type == "enum_assignment":
            name = _identifier_text(child, source, {"property_identifier", "identifier"})
            value_node = next(
                (
                    item
                    for item in child.children
                    if item.is_named and item.type not in {"property_identifier", "identifier"}
                ),
                None,
            )
            values.append(_literal_or_name(value_node, name, source))
        elif child.type in {"property_identifier", "identifier"}:
            values.append(_text(child, source))
    return values


def _literal_or_name(value_node: Node | None, name: str | None, source: bytes) -> str:
    if value_node is None:
        return name or ""
    value = _text(value_node, source)
    if value_node.type == "string":
        return _strip_quotes(value)
    return value


def _function_params(node: Node, source: bytes) -> list[str]:
    params_node = _first_child(node, "formal_parameters")
    if params_node is None:
        return []
    params: list[str] = []
    for child in params_node.children:
        if child.type in {"required_parameter", "optional_parameter"}:
            params.append(_text(child, source))
        elif child.type == "identifier":
            params.append(_text(child, source))
    return params


def _return_type(node: Node, source: bytes) -> str | None:
    for child in node.children:
        if child.type == "type_annotation":
            return _type_annotation_text(child, source)
    return None


def _type_annotation_text(node: Node | None, source: bytes) -> str | None:
    if node is None:
        return None
    text = _text(node, source).strip()
    if text.startswith(":"):
        text = text[1:].strip()
    return text


def _callable_type(name: str) -> str:
    if re.match(r"^use[A-Z0-9_]", name):
        return "hook"
    if name[:1].isupper():
        return "component"
    return "function"


def _callable_signature(
    name: str, params: list[str], return_type: str | None, node_type: str
) -> str:
    signature = f"function {name}({', '.join(params)})"
    if node_type == "function" and return_type is not None:
        signature += f" -> {return_type}"
    elif node_type == "hook" and return_type is not None:
        signature += f" -> {return_type}"
    return signature


def _import_names(node: Node, source: bytes) -> list[str]:
    clause = _first_child(node, "import_clause")
    if clause is None:
        return []
    names: list[str] = []
    for item in _walk(clause):
        if item.type in {"identifier", "type_identifier"}:
            text = _text(item, source)
            if text not in names:
                names.append(text)
    return names


def _walk(node: Node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _strip_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] in {'"', "'"} and value[-1] == value[0]:
        return value[1:-1]
    return value


def _is_local_ts_import(module: str, current_file: Path, project_root: Path) -> bool:
    if not module.startswith(("./", "../")):
        return False
    base = (current_file.parent / module).resolve()
    candidates = [
        base.with_suffix(".ts"),
        base.with_suffix(".tsx"),
        base / "index.ts",
        base / "index.tsx",
    ]
    return any(
        candidate.exists()
        and candidate.is_file()
        and candidate.resolve().is_relative_to(project_root)
        for candidate in candidates
    )
