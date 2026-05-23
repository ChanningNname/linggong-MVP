from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from linggong_mvp.models import CodeEdge, CodeNode, ParseError, ParseResult
from linggong_mvp.parser.base import BaseParser

HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


class PythonParser(BaseParser):
    language = "python"
    extensions = (".py",)

    def parse_file(self, file_path: Path, project_root: Path) -> ParseResult:
        relative_path = _relative_posix(file_path, project_root)
        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=relative_path)
        except SyntaxError as exc:
            return ParseResult(
                nodes=[],
                edges=[],
                errors=[
                    ParseError(
                        file_path=relative_path,
                        message=exc.msg,
                        line_number=exc.lineno,
                    )
                ],
            )
        except OSError as exc:
            return ParseResult(
                nodes=[],
                edges=[],
                errors=[ParseError(file_path=relative_path, message=str(exc))],
            )

        context = _ParseContext(
            file_path=relative_path,
            project_root=project_root.resolve(),
            current_file=file_path.resolve(),
            source=source,
        )
        for statement in tree.body:
            if isinstance(statement, (ast.Import, ast.ImportFrom)):
                context.add_import(statement)
            elif isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                context.add_function(statement)
            elif isinstance(statement, ast.ClassDef):
                context.add_class(statement)
        return ParseResult(nodes=context.nodes, edges=context.edges, errors=context.errors)


class _ParseContext:
    def __init__(self, file_path: str, project_root: Path, current_file: Path, source: str):
        self.file_path = file_path
        self.project_root = project_root
        self.current_file = current_file
        self.source = source
        self.nodes: list[CodeNode] = []
        self.edges: list[CodeEdge] = []
        self.errors: list[ParseError] = []
        self._seen_ids: set[str] = set()
        self._python_modules = _build_python_module_index(project_root)

    def add_import(self, statement: ast.Import | ast.ImportFrom) -> None:
        import_info = self._build_import_info(statement)
        if import_info is None:
            return
        module, names, name, qualified_name, signature = import_info
        node = CodeNode(
            id=_node_id(self.file_path, "import", f"import:{statement.lineno}"),
            type="import",
            name=name,
            qualified_name=qualified_name,
            file_path=self.file_path,
            language="python",
            line_start=statement.lineno,
            line_end=getattr(statement, "end_lineno", statement.lineno),
            signature=signature,
            metadata={"module": module, "names": names, "is_external": False},
        )
        self._add_node(node)

    def add_function(self, statement: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        metadata = _function_metadata(statement)
        signature = _function_signature(statement, metadata)
        node = CodeNode(
            id=_node_id(self.file_path, "function", statement.name),
            type="function",
            name=statement.name,
            qualified_name=statement.name,
            file_path=self.file_path,
            language="python",
            line_start=statement.lineno,
            line_end=getattr(statement, "end_lineno", statement.lineno),
            signature=signature,
            metadata=metadata,
        )
        self._add_node(node)
        endpoint = self._endpoint_node(statement)
        if endpoint is not None:
            self._add_node(endpoint)

    def add_class(self, statement: ast.ClassDef) -> None:
        bases = [_base_name(base) for base in statement.bases]
        bases = [base for base in bases if base]
        if _contains_base(bases, "Enum"):
            self._add_enum(statement, bases)
            return

        node_type = "model" if _contains_base(bases, "BaseModel") else "class"
        owner_id = _node_id(self.file_path, node_type, statement.name)
        signature = f"class {statement.name}"
        if bases:
            signature += f"({', '.join(bases)})"
        node = CodeNode(
            id=owner_id,
            type=node_type,
            name=statement.name,
            qualified_name=statement.name,
            file_path=self.file_path,
            language="python",
            line_start=statement.lineno,
            line_end=getattr(statement, "end_lineno", statement.lineno),
            signature=signature,
            metadata={"bases": bases},
        )
        self._add_node(node)

        for child in statement.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._add_method(child, statement.name)
            elif isinstance(child, ast.AnnAssign):
                self._add_annotated_field(child, statement.name, owner_id, node_type)
            elif isinstance(child, ast.Assign):
                self._add_assign_field(child, statement.name, owner_id, node_type)

    def _add_enum(self, statement: ast.ClassDef, bases: list[str]) -> None:
        values: list[str] = []
        for child in statement.body:
            if isinstance(child, ast.Assign):
                for target in child.targets:
                    if isinstance(target, ast.Name):
                        values.append(_enum_value(target.id, child.value))
            elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                values.append(_enum_value(child.target.id, child.value))
        signature_values = " | ".join(values)
        node = CodeNode(
            id=_node_id(self.file_path, "enum", statement.name),
            type="enum",
            name=statement.name,
            qualified_name=statement.name,
            file_path=self.file_path,
            language="python",
            line_start=statement.lineno,
            line_end=getattr(statement, "end_lineno", statement.lineno),
            signature=f"enum {statement.name} = {signature_values}",
            metadata={"values": values},
        )
        self._add_node(node)

    def _add_method(
        self,
        statement: ast.FunctionDef | ast.AsyncFunctionDef,
        owner_name: str,
    ) -> None:
        metadata = _function_metadata(statement)
        qualified_name = f"{owner_name}.{statement.name}"
        params = ", ".join(metadata["params"])
        prefix = "async " if metadata["is_async"] else ""
        signature = f"{prefix}{qualified_name}({params})"
        if metadata["return_type"] is not None:
            signature += f" -> {metadata['return_type']}"
        node = CodeNode(
            id=_node_id(self.file_path, "method", qualified_name),
            type="method",
            name=statement.name,
            qualified_name=qualified_name,
            file_path=self.file_path,
            language="python",
            line_start=statement.lineno,
            line_end=getattr(statement, "end_lineno", statement.lineno),
            signature=signature,
            metadata=metadata,
        )
        self._add_node(node)

    def _add_annotated_field(
        self,
        statement: ast.AnnAssign,
        owner_name: str,
        owner_id: str,
        owner_type: str,
    ) -> None:
        if not isinstance(statement.target, ast.Name):
            return
        field_name = statement.target.id
        type_hint = ast.unparse(statement.annotation)
        default = _default_text(statement.value)
        required = _field_required(owner_type, type_hint, has_default=statement.value is not None)
        self._add_field(
            field_name=field_name,
            owner_name=owner_name,
            owner_id=owner_id,
            type_hint=type_hint,
            required=required,
            default=default,
            line_start=statement.lineno,
            line_end=getattr(statement, "end_lineno", statement.lineno),
        )

    def _add_assign_field(
        self,
        statement: ast.Assign,
        owner_name: str,
        owner_id: str,
        owner_type: str,
    ) -> None:
        for target in statement.targets:
            if not isinstance(target, ast.Name):
                continue
            self._add_field(
                field_name=target.id,
                owner_name=owner_name,
                owner_id=owner_id,
                type_hint=None,
                required=False if owner_type == "model" else None,
                default=_default_text(statement.value),
                line_start=statement.lineno,
                line_end=getattr(statement, "end_lineno", statement.lineno),
            )

    def _add_field(
        self,
        field_name: str,
        owner_name: str,
        owner_id: str,
        type_hint: str | None,
        required: bool | None,
        default: str | None,
        line_start: int,
        line_end: int,
    ) -> None:
        qualified_name = f"{owner_name}.{field_name}"
        signature = field_name
        if type_hint is not None:
            signature += f": {type_hint}"
        if default is not None:
            signature += f" = {default}"
        node = CodeNode(
            id=_node_id(self.file_path, "field", qualified_name),
            type="field",
            name=field_name,
            qualified_name=qualified_name,
            file_path=self.file_path,
            language="python",
            line_start=line_start,
            line_end=line_end,
            signature=signature,
            metadata={
                "owner_id": owner_id,
                "owner_name": owner_name,
                "type_hint": type_hint,
                "required": required,
                "default": default,
            },
        )
        if self._add_node(node):
            self.edges.append(CodeEdge(owner_id, node.id, "has_field"))

    def _endpoint_node(
        self, statement: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> CodeNode | None:
        for decorator in statement.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            if not isinstance(decorator.func, ast.Attribute):
                continue
            if decorator.func.attr not in HTTP_METHODS:
                continue
            if not isinstance(decorator.func.value, ast.Name):
                continue
            if decorator.func.value.id not in {"router", "app"}:
                continue
            if not decorator.args or not isinstance(decorator.args[0], ast.Constant):
                continue
            path_value = decorator.args[0].value
            if not isinstance(path_value, str):
                continue

            method = decorator.func.attr.upper()
            endpoint_name = f"{method} {path_value}"
            response_model = None
            for keyword in decorator.keywords:
                if keyword.arg == "response_model":
                    response_model = ast.unparse(keyword.value)
                    break
            signature = endpoint_name
            if response_model is not None:
                signature += f" -> {response_model}"
            return CodeNode(
                id=_node_id(self.file_path, "api_endpoint", endpoint_name),
                type="api_endpoint",
                name=endpoint_name,
                qualified_name=endpoint_name,
                file_path=self.file_path,
                language="python",
                line_start=decorator.lineno,
                line_end=getattr(decorator, "end_lineno", decorator.lineno),
                signature=signature,
                metadata={
                    "http_method": method,
                    "path": path_value,
                    "handler_name": statement.name,
                    "response_model": response_model,
                    "decorator_text": ast.get_source_segment(self.source, decorator)
                    or ast.unparse(decorator),
                },
            )
        return None

    def _build_import_info(
        self,
        statement: ast.Import | ast.ImportFrom,
    ) -> tuple[str, list[str], str, str, str] | None:
        if isinstance(statement, ast.Import):
            module_names = [alias.name for alias in statement.names]
            if not any(_is_absolute_local_import(name, self._python_modules) for name in module_names):
                return None
            name = "import " + ", ".join(
                _alias_text(alias.name, alias.asname) for alias in statement.names
            )
            first_module = module_names[0]
            return (
                first_module,
                module_names,
                name,
                f"{first_module}:{','.join(module_names)}",
                name,
            )

        module = statement.module or ""
        names = [alias.name for alias in statement.names]
        is_local = statement.level > 0 or _is_absolute_local_import(module, self._python_modules)
        if not is_local:
            return None
        module_text = "." * statement.level + module
        name = f"from {module_text} import " + ", ".join(
            _alias_text(alias.name, alias.asname) for alias in statement.names
        )
        return (
            module_text,
            names,
            name,
            f"{module_text}:{','.join(names)}",
            name,
        )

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


def _relative_posix(file_path: Path, project_root: Path) -> str:
    return file_path.resolve().relative_to(project_root.resolve()).as_posix()


def _node_id(file_path: str, node_type: str, qualified_name_or_name: str) -> str:
    return f"{file_path}::{node_type}::{qualified_name_or_name}"


def _function_metadata(statement: ast.FunctionDef | ast.AsyncFunctionDef) -> dict[str, Any]:
    return {
        "params": [_parameter_text(arg) for arg in statement.args.args],
        "return_type": ast.unparse(statement.returns) if statement.returns else None,
        "is_async": isinstance(statement, ast.AsyncFunctionDef),
    }


def _function_signature(
    statement: ast.FunctionDef | ast.AsyncFunctionDef, metadata: dict[str, Any]
) -> str:
    prefix = "async def" if metadata["is_async"] else "def"
    signature = f"{prefix} {statement.name}({', '.join(metadata['params'])})"
    if metadata["return_type"] is not None:
        signature += f" -> {metadata['return_type']}"
    return signature


def _parameter_text(arg: ast.arg) -> str:
    if arg.annotation is None:
        return arg.arg
    return f"{arg.arg}: {ast.unparse(arg.annotation)}"


def _base_name(base: ast.expr) -> str | None:
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return ast.unparse(base)
    if isinstance(base, ast.Subscript):
        return ast.unparse(base)
    return None


def _contains_base(bases: list[str], name: str) -> bool:
    return any(base == name or base.endswith(f".{name}") for base in bases)


def _default_text(value: ast.expr | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, ast.Constant) and value.value is None:
        return "None"
    return ast.unparse(value)


def _field_required(owner_type: str, type_hint: str, has_default: bool) -> bool | None:
    if owner_type != "model":
        return None
    if has_default:
        return False
    return not _allows_none(type_hint)


def _allows_none(type_hint: str) -> bool:
    compact = type_hint.replace(" ", "")
    return (
        "Optional[" in type_hint
        or "|None" in compact
        or "None|" in compact
        or compact == "None"
    )


def _enum_value(member_name: str, value: ast.expr | None) -> str:
    if isinstance(value, ast.Constant):
        return str(value.value)
    return member_name


def _alias_text(name: str, asname: str | None) -> str:
    if asname:
        return f"{name} as {asname}"
    return name


def _build_python_module_index(project_root: Path) -> set[str]:
    modules: set[str] = set()
    for path in project_root.rglob("*.py"):
        relative = path.relative_to(project_root)
        parts = list(relative.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if not parts:
            continue
        dotted = ".".join(parts)
        modules.add(dotted)
        if parts[0] == "src" and len(parts) > 1:
            modules.add(".".join(parts[1:]))
    return modules


def _is_absolute_local_import(module: str, module_index: set[str]) -> bool:
    return module in module_index or any(
        candidate.startswith(f"{module}.") for candidate in module_index
    )
