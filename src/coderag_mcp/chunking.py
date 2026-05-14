from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path
from langchain_text_splitters import (
    Language,
    RecursiveCharacterTextSplitter,
)

from .config import Settings
from .models import ChunkDraft, LoadedSource
from .utils import short_excerpt, tokenize


# Regex patterns for metadata extraction
_PY_IMPORT_RE = re.compile(r"^(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.MULTILINE)
_TS_IMPORT_RE = re.compile(r"^\s*import\s+(?:type\s+)?(?:.+?from\s+)?[\"']([^\"']+)[\"']", re.MULTILINE)
_SYMBOL_RE = re.compile(
    r"^(?:async\s+def|def|class|function|export\s+function|export\s+class|const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$", re.MULTILINE)

# TypeScript/JavaScript enhanced patterns
_TS_JS_CLASS_RE = re.compile(r'^(?:export\s+)?(?:abstract\s+)?class\s+([A-Za-z_][A-Za-z0-9_]*)', re.MULTILINE)
_TS_JS_FUNCTION_RE = re.compile(
    r'^(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z_][A-Za-z0-9_]*)'
    r'|^(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:async\s+)?\(',
    re.MULTILINE,
)
_TS_JS_ARROW_FUNC_RE = re.compile(
    r'^(?:export\s+(?:default\s+)?)?(?:const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\(([^)]*)\)\s*=>',
    re.MULTILINE,
)
_TS_JS_INTERFACE_RE = re.compile(r'^(?:export\s+)?interface\s+([A-Za-z_][A-Za-z0-9_]*)', re.MULTILINE)
_TS_JS_TYPE_RE = re.compile(r'^(?:export\s+)?type\s+([A-Za-z_][A-Za-z0-9_]*)\s*=', re.MULTILINE)

# Language mapping for LangChain
LANGUAGE_MAP = {
    "python": Language.PYTHON,
    "typescript": Language.TS,
    "javascript": Language.JS,
    "markdown": Language.MARKDOWN,
}


@dataclass
class FunctionInfo:
    """Information about a function/method extracted from AST."""

    name: str
    signature: str
    docstring: str | None
    is_async: bool
    start_line: int
    end_line: int
    parameters: list[str]
    decorators: list[str]
    is_method: bool = False
    class_name: str | None = None


@dataclass
class ClassInfo:
    """Information about a class extracted from AST."""

    name: str
    docstring: str | None
    start_line: int
    end_line: int
    bases: list[str]
    methods: list[FunctionInfo]
    decorators: list[str]


@dataclass
class ImportInfo:
    """Information about an import statement."""

    module: str
    names: list[str]
    alias: str | None
    is_from_import: bool
    line_number: int


@dataclass
class ASTInfo:
    """Complete AST information for a source file."""

    functions: list[FunctionInfo]
    classes: list[ClassInfo]
    imports: list[ImportInfo]
    docstring: str | None


def ast_chunk_code(loaded: LoadedSource, title: str, settings: Settings) -> list[ChunkDraft]:
    """Chunk code using AST parsing for Python and enhanced parsing for TS/JS.

    Strategy:
    - Parse code into AST (Python) or use enhanced regex patterns (TS/JS)
    - Create chunks per function/class when possible
    - Fallback to recursive splitting for very large functions
    - Extract and store AST metadata in chunks
    """
    language = loaded.metadata.language.lower()

    if language == "python":
        return _ast_chunk_python(loaded, title, settings)
    elif language in {"typescript", "javascript"}:
        return _ast_chunk_typescript_javascript(loaded, title, settings)
    else:
        # Fallback to existing chunking for unsupported languages
        return _chunk_source(loaded, title, settings)


def _ast_chunk_python(loaded: LoadedSource, title: str, settings: Settings) -> list[ChunkDraft]:
    """Chunk Python code using AST parsing."""
    try:
        ast_info = _parse_python_ast(loaded.content)
    except (SyntaxError, ValueError):
        # Fallback to standard chunking if parsing fails
        return _chunk_source(loaded, title, settings)

    chunks: list[ChunkDraft] = []
    current_chunk_text = []
    current_start_line = 0
    chunk_ordinal = 0

    # Collect all top-level nodes sorted by start line
    top_level_nodes = []
    top_level_nodes.extend(
        (f.start_line, f.end_line, f)
        for f in ast_info.functions if not f.is_method
    )
    top_level_nodes.extend(
        (c.start_line, c.end_line, c)
        for c in ast_info.classes
    )
    top_level_nodes.sort(key=lambda x: x[0])

    # Extract imports and module docstring separately
    imports_text = _extract_imports_section(ast_info.imports, loaded.content)
    module_docstring = ast_info.docstring

    # Create chunks for each top-level node
    for start_line, end_line, node_info in top_level_nodes:
        # Check if we need to create a chunk for accumulated content
        if current_chunk_text and start_line > current_start_line:
            chunk_text = "\n".join(current_chunk_text)
            if len(tokenize(chunk_text)) > settings.chunk_size // 4:
                chunks.append(_create_ast_chunk(
                    chunk_ordinal,
                    chunk_text,
                    loaded,
                    title,
                    current_start_line,
                    start_line - 1,
                    ASTInfo([], [], [], None),
                ))
                chunk_ordinal += 1
                current_chunk_text = []

        # Extract the actual code for this node
        lines = loaded.content.split("\n")
        node_lines = lines[start_line - 1:end_line]
        node_text = "\n".join(node_lines)

        # Add imports and docstring if not already included
        if chunk_ordinal == 0:
            context_lines = []
            if imports_text:
                context_lines.append(imports_text)
            if module_docstring:
                context_lines.append(module_docstring)
            if context_lines:
                node_text = "\n\n".join(context_lines + [node_text])

        # Determine if node is too large and needs splitting
        if len(tokenize(node_text)) > settings.chunk_size:
            # Use recursive splitting for very large nodes
            sub_chunks = _split_large_code_block(
                node_text,
                loaded,
                title,
                start_line,
                settings,
                node_info,
            )
            chunks.extend(sub_chunks)
            chunk_ordinal = len(chunks)
        else:
            # Create chunk for this node
            node_ast_info = _extract_node_ast_info(node_info)
            chunks.append(_create_ast_chunk(
                chunk_ordinal,
                node_text,
                loaded,
                title,
                start_line,
                end_line,
                node_ast_info,
            ))
            chunk_ordinal += 1

        current_chunk_text = []
        current_start_line = end_line + 1

    # Handle any remaining content
    if not chunks:
        return [_make_fallback_chunk(loaded, title, "code")]

    return chunks


def _ast_chunk_typescript_javascript(
    loaded: LoadedSource,
    title: str,
    settings: Settings,
) -> list[ChunkDraft]:
    """Chunk TypeScript/JavaScript code using enhanced structure-aware parsing."""
    try:
        ast_info = _parse_typescript_javascript_ast(loaded.content)
    except Exception:
        # Fallback to standard chunking if parsing fails
        return _chunk_source(loaded, title, settings)

    chunks: list[ChunkDraft] = []
    lines = loaded.content.split("\n")
    current_chunk_text: list[str] = []
    current_chunk_start = 0
    chunk_ordinal = 0
    bracket_depth = 0
    paren_depth = 0

    # Extract imports
    imports_text = _extract_ts_js_imports_section(loaded.content)

    for line_num, line in enumerate(lines, start=1):
        # Track nesting depth
        bracket_depth += line.count("{") - line.count("}")
        paren_depth += line.count("(") - line.count(")")

        # Detect top-level structure boundaries (depth 0 after line processing)
        if bracket_depth == 0 and paren_depth == 0:
            # Check if this line starts a new top-level declaration
            if _is_top_level_declaration(line):
                # Create chunk for accumulated content
                if current_chunk_text:
                    chunk_text = "\n".join(current_chunk_text)
                    if chunk_text.strip():
                        if len(tokenize(chunk_text)) > settings.chunk_size:
                            sub_chunks = _split_large_code_block(
                                chunk_text,
                                loaded,
                                title,
                                current_chunk_start,
                                settings,
                                None,
                            )
                            chunks.extend(sub_chunks)
                        else:
                            chunk = _create_ast_chunk(
                                chunk_ordinal,
                                chunk_text,
                                loaded,
                                title,
                                current_chunk_start,
                                line_num - 1,
                                ast_info,
                            )
                            chunks.append(chunk)
                            chunk_ordinal += 1

                    current_chunk_text = []
                    current_chunk_start = line_num

        current_chunk_text.append(line)

    # Handle final chunk
    if current_chunk_text:
        chunk_text = "\n".join(current_chunk_text)
        if chunk_text.strip():
            if chunk_ordinal == 0 and imports_text:
                chunk_text = imports_text + "\n\n" + chunk_text

            if len(tokenize(chunk_text)) > settings.chunk_size:
                sub_chunks = _split_large_code_block(
                    chunk_text,
                    loaded,
                    title,
                    current_chunk_start,
                    settings,
                    None,
                )
                chunks.extend(sub_chunks)
            else:
                chunk = _create_ast_chunk(
                    chunk_ordinal,
                    chunk_text,
                    loaded,
                    title,
                    current_chunk_start,
                    len(lines),
                    ast_info,
                )
                chunks.append(chunk)

    return chunks or [_make_fallback_chunk(loaded, title, "code")]


def _parse_python_ast(code: str) -> ASTInfo:
    """Parse Python code and extract AST information."""
    tree = ast.parse(code)

    functions: list[FunctionInfo] = []
    classes: list[ClassInfo] = []
    imports: list[ImportInfo] = []

    module_docstring = ast.get_docstring(tree)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(ImportInfo(
                    module=alias.name,
                    names=[alias.name],
                    alias=alias.asname,
                    is_from_import=False,
                    line_number=node.lineno,
                ))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                imports.append(ImportInfo(
                    module=module,
                    names=[alias.name],
                    alias=alias.asname,
                    is_from_import=True,
                    line_number=node.lineno,
                ))

    # Collect function and class definitions from top-level only
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            func_info = _extract_function_info(node)
            functions.append(func_info)
        elif isinstance(node, ast.ClassDef):
            class_info = _extract_class_info(node)
            classes.append(class_info)

    return ASTInfo(
        functions=functions,
        classes=classes,
        imports=imports,
        docstring=module_docstring,
    )


def _extract_function_info(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    class_name: str | None = None,
) -> FunctionInfo:
    """Extract information from a function node."""
    is_async = isinstance(node, ast.AsyncFunctionDef)

    # Extract parameters
    parameters = []
    for arg in node.args.args:
        param_parts = [arg.arg]
        if arg.annotation:
            param_parts.append(f": {_get_annotation_str(arg.annotation)}")
        parameters.append("".join(param_parts))

    signature = f"{node.name}({', '.join(parameters)})"

    # Extract decorators
    decorators = []
    for decorator in node.decorator_list:
        decorators.append(_get_decorator_str(decorator))

    # Get docstring
    docstring = ast.get_docstring(node)

    # Determine end line
    end_line = node.end_lineno or node.lineno

    return FunctionInfo(
        name=node.name,
        signature=signature,
        docstring=docstring,
        is_async=is_async,
        start_line=node.lineno,
        end_line=end_line,
        parameters=parameters,
        decorators=decorators,
        is_method=class_name is not None,
        class_name=class_name,
    )


def _extract_class_info(node: ast.ClassDef) -> ClassInfo:
    """Extract information from a class node."""
    # Extract base classes
    bases = []
    for base in node.bases:
        bases.append(_get_annotation_str(base))

    # Extract methods
    methods: list[FunctionInfo] = []
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            method_info = _extract_function_info(item, class_name=node.name)
            methods.append(method_info)

    # Extract decorators
    decorators = []
    for decorator in node.decorator_list:
        decorators.append(_get_decorator_str(decorator))

    # Get docstring
    docstring = ast.get_docstring(node)

    # Determine end line
    end_line = node.end_lineno or node.lineno

    return ClassInfo(
        name=node.name,
        docstring=docstring,
        start_line=node.lineno,
        end_line=end_line,
        bases=bases,
        methods=methods,
        decorators=decorators,
    )


def _get_annotation_str(node: ast.expr) -> str:
    """Convert an annotation node to string representation."""
    try:
        return ast.unparse(node)
    except AttributeError:
        # Fallback for older Python versions
        return str(type(node).__name__)


def _get_decorator_str(decorator: ast.expr) -> str:
    """Convert a decorator node to string representation."""
    try:
        return ast.unparse(decorator)
    except AttributeError:
        return str(type(decorator).__name__)


def _parse_typescript_javascript_ast(code: str) -> ASTInfo:
    """Parse TypeScript/JavaScript code using enhanced regex patterns."""
    functions: list[FunctionInfo] = []
    classes: list[ClassInfo] = []
    imports: list[ImportInfo] = []

    lines = code.split("\n")

    # Extract imports
    for line_num, line in enumerate(lines, start=1):
        import_matches = _TS_IMPORT_RE.findall(line)
        for module in import_matches:
            imports.append(ImportInfo(
                module=module,
                names=[module],
                alias=None,
                is_from_import=True,
                line_number=line_num,
            ))

    # Extract classes
    for match in _TS_JS_CLASS_RE.finditer(code):
        name = match.group(1)
        start_line = code[:match.start()].count("\n") + 1

        # Try to find end of class by tracking braces
        bracket_count = 0
        in_class = False
        end_line = start_line

        for i, line in enumerate(lines[start_line - 1:], start=start_line):
            bracket_count += line.count("{") - line.count("}")
            if in_class and bracket_count == 0:
                end_line = i
                break
            if bracket_count > 0:
                in_class = True

        # Extract methods from class
        methods = []
        class_content = "\n".join(lines[start_line - 1:end_line])

        for func_match in _TS_JS_FUNCTION_RE.finditer(class_content):
            func_name = func_match.group(1) or func_match.group(2)
            if func_name:
                methods.append(FunctionInfo(
                    name=func_name,
                    signature=f"{func_name}()",
                    docstring=None,
                    is_async="async" in func_match.group(0),
                    start_line=start_line + class_content[:func_match.start()].count("\n") + 1,
                    end_line=start_line + class_content[:func_match.end()].count("\n") + 1,
                    parameters=[],
                    decorators=[],
                    is_method=True,
                    class_name=name,
                ))

        classes.append(ClassInfo(
            name=name,
            docstring=None,
            start_line=start_line,
            end_line=end_line,
            bases=[],
            methods=methods,
            decorators=[],
        ))

    # Extract functions (non-class)
    for match in _TS_JS_FUNCTION_RE.finditer(code):
        # Skip if this is inside a class (rough heuristic)
        line_pos = code[:match.start()].count("\n")
        is_in_class = any(c.start_line <= line_pos + 1 <= c.end_line for c in classes)

        if not is_in_class:
            func_name = match.group(1) or match.group(2)
            if func_name:
                functions.append(FunctionInfo(
                    name=func_name,
                    signature=f"{func_name}()",
                    docstring=None,
                    is_async="async" in match.group(0),
                    start_line=line_pos + 1,
                    end_line=line_pos + code[:match.end()].count("\n") + 1,
                    parameters=[],
                    decorators=[],
                ))

    # Extract arrow functions at top level
    for match in _TS_JS_ARROW_FUNC_RE.finditer(code):
        func_name = match.group(1)
        params = match.group(2) if match.group(2) else ""
        line_pos = code[:match.start()].count("\n")

        functions.append(FunctionInfo(
            name=func_name,
            signature=f"{func_name}({params}) =>",
            docstring=None,
            is_async=False,
            start_line=line_pos + 1,
            end_line=line_pos + code[:match.end()].count("\n") + 1,
            parameters=[p.strip() for p in params.split(",") if p.strip()],
            decorators=[],
        ))

    return ASTInfo(
        functions=functions,
        classes=classes,
        imports=imports,
        docstring=None,
    )


def _extract_imports_section(imports: list[ImportInfo], code: str) -> str:
    """Extract the imports section from Python code."""
    if not imports:
        return ""

    lines = code.split("\n")
    import_lines: list[str] = []

    for imp in imports:
        if 0 < imp.line_number <= len(lines):
            import_lines.append(lines[imp.line_number - 1].strip())

    return "\n".join(sorted(set(import_lines)))


def _extract_ts_js_imports_section(code: str) -> str:
    """Extract the imports section from TypeScript/JavaScript code."""
    import_lines: list[str] = []
    for match in _TS_IMPORT_RE.finditer(code):
        line_start = code.rfind("\n", 0, match.start()) + 1
        line_end = code.find("\n", match.start())
        if line_end == -1:
            line_end = len(code)
        line = code[line_start:line_end].strip()
        if line and line not in import_lines:
            import_lines.append(line)

    return "\n".join(sorted(import_lines))


def _extract_node_ast_info(node_info: object | None) -> ASTInfo:
    """Create ASTInfo for a single node."""
    if isinstance(node_info, FunctionInfo):
        return ASTInfo(
            functions=[node_info],
            classes=[],
            imports=[],
            docstring=node_info.docstring,
        )
    elif isinstance(node_info, ClassInfo):
        return ASTInfo(
            functions=node_info.methods,
            classes=[node_info],
            imports=[],
            docstring=node_info.docstring,
        )
    return ASTInfo(functions=[], classes=[], imports=[], docstring=None)


def _split_large_code_block(
    code: str,
    loaded: LoadedSource,
    title: str,
    start_line: int,
    settings: Settings,
    node_info: object | None,
) -> list[ChunkDraft]:
    """Split a large code block using recursive character splitting."""
    language = loaded.metadata.language.lower()
    langchain_lang = LANGUAGE_MAP.get(language)

    if langchain_lang:
        splitter = RecursiveCharacterTextSplitter.from_language(
            language=langchain_lang,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
    else:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )

    splits = splitter.split_text(code)
    chunks: list[ChunkDraft] = []

    for ordinal, split_text in enumerate(splits):
        ast_info = _extract_node_ast_info(node_info) if node_info else ASTInfo([], [], [], None)
        chunks.append(_create_ast_chunk(
            ordinal,
            split_text,
            loaded,
            title,
            start_line,
            start_line + len(split_text.split("\n")) - 1,
            ast_info,
        ))

    return chunks


def _create_ast_chunk(
    ordinal: int,
    content: str,
    _loaded: LoadedSource,
    title: str,
    _start_line: int,
    _end_line: int,
    ast_info: ASTInfo,
) -> ChunkDraft:
    """Create a ChunkDraft with AST-derived metadata."""
    # Build symbols list with enhanced information
    symbols: list[str] = []

    for func in ast_info.functions:
        if func.is_method and func.class_name:
            symbols.append(f"{func.class_name}.{func.name}")
        else:
            symbols.append(func.name)

    for cls in ast_info.classes:
        symbols.append(cls.name)
        for method in cls.methods:
            symbols.append(f"{cls.name}.{method.name}")

    # Build imports list
    imports = sorted(set(
        imp.module for imp in ast_info.imports if imp.module
    ))

    # Infer section path
    if ast_info.classes:
        section_path = f"{ast_info.classes[0].name} class"
    elif ast_info.functions:
        func = ast_info.functions[0]
        if func.is_method and func.class_name:
            section_path = f"{func.class_name}.{func.name} method"
        else:
            section_path = f"{func.name} function"
    else:
        section_path = _infer_section_path(content, "code")

    # Build summary using AST info
    summary_parts = []
    if ast_info.docstring:
        summary_parts.append(short_excerpt(ast_info.docstring, limit=120))

    if ast_info.functions:
        func_names = ", ".join(f.name for f in ast_info.functions[:3])
        if len(ast_info.functions) > 3:
            func_names += f" and {len(ast_info.functions) - 3} more"
        summary_parts.append(f"Functions: {func_names}")

    if ast_info.classes:
        class_names = ", ".join(c.name for c in ast_info.classes[:3])
        if len(ast_info.classes) > 3:
            class_names += f" and {len(ast_info.classes) - 3} more"
        summary_parts.append(f"Classes: {class_names}")

    summary = " | ".join(summary_parts) if summary_parts else short_excerpt(content, limit=180)

    return ChunkDraft(
        ordinal=ordinal,
        chunk_kind="code",
        section_path=section_path,
        summary=summary,
        content=content,
        lexical_text=_build_lexical_text(title, section_path, content, imports, symbols),
        symbols=symbols,
        imports=imports,
        token_count=len(tokenize(content)),
        title=title,
    )


def _is_top_level_declaration(line: str) -> bool:
    """Check if a line starts a top-level declaration in TS/JS."""
    stripped = line.strip()

    # Check for class declarations
    if _TS_JS_CLASS_RE.match(stripped):
        return True

    # Check for function declarations
    if _TS_JS_FUNCTION_RE.match(stripped):
        return True

    # Check for arrow function assignments
    if _TS_JS_ARROW_FUNC_RE.match(stripped):
        return True

    # Check for interface declarations
    if _TS_JS_INTERFACE_RE.match(stripped):
        return True

    # Check for type declarations
    if _TS_JS_TYPE_RE.match(stripped):
        return True

    return False


def build_document(
    loaded: LoadedSource,
    settings: Settings,
) -> tuple[dict[str, object], list[ChunkDraft]]:
    """Build a document and its chunks from a loaded source.

    Strategy:
    - Code files (Python, TypeScript, JavaScript): Use AST-based chunking by default
      for better function/class boundary preservation and metadata extraction
    - Markdown: Use markdown splitter (preserves section boundaries)
    - Notebooks: Custom cell-aware chunking

    Falls back to LangChain RecursiveCharacterTextSplitter if AST parsing fails.
    """
    title = loaded.metadata.title or _infer_title(loaded)

    # Use AST chunking for code files, with fallback to standard chunking
    language = loaded.metadata.language.lower()
    if loaded.content_type != "notebook" and language in {"python", "typescript", "javascript"}:
        chunks = ast_chunk_code(loaded, title, settings)
    else:
        chunks = _chunk_source(loaded, title, settings)

    document = {
        "document_id": loaded.source_hash,
        "source_url": loaded.source_url,
        "vendor": loaded.metadata.vendor,
        "framework": loaded.metadata.framework,
        "language": loaded.metadata.language,
        "domain": loaded.metadata.domain,
        "subdomain": loaded.metadata.subdomain,
        "topics": loaded.metadata.topics,
        "source_kind": loaded.metadata.source_kind,
        "title": title,
        "source_hash": loaded.source_hash,
        "content_hash": loaded.content_hash,
        "catalog_text": _build_catalog_text(loaded, title, chunks),
    }
    return document, chunks


def _chunk_source(loaded: LoadedSource, title: str, settings: Settings) -> list[ChunkDraft]:
    """Chunk source content using LangChain text splitters.

    Strategy:
    - Code files: Use language-specific splitter (preserves function/class boundaries)
    - Markdown: Use markdown splitter (preserves section boundaries)
    - Notebooks: Custom cell-aware chunking
    """
    if loaded.content_type == "notebook":
        return _chunk_notebook(loaded, title, settings)

    language = loaded.metadata.language.lower()
    langchain_lang = LANGUAGE_MAP.get(language)

    if langchain_lang:
        # Language-aware chunking (Python, TypeScript, JavaScript, Markdown)
        splitter = RecursiveCharacterTextSplitter.from_language(
            language=langchain_lang,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        splits = splitter.split_text(loaded.content)
        return _splits_to_chunks(splits, loaded, title, "code" if language != "markdown" else "doc")

    # Fallback: generic chunking for unknown languages
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    splits = splitter.split_text(loaded.content)
    return _splits_to_chunks(splits, loaded, title, "code")


def _splits_to_chunks(
    splits: list[str],
    loaded: LoadedSource,
    title: str,
    chunk_kind: str,
) -> list[ChunkDraft]:
    """Convert LangChain splits to ChunkDraft objects."""
    chunks: list[ChunkDraft] = []
    for ordinal, split_text in enumerate(splits):
        # Extract metadata from the split
        symbols = sorted(set(_SYMBOL_RE.findall(split_text)))
        imports = _extract_imports(split_text, loaded.metadata.language)
        section_path = _infer_section_path(split_text, chunk_kind)

        chunk = ChunkDraft(
            ordinal=ordinal,
            chunk_kind=chunk_kind,
            section_path=section_path,
            summary=short_excerpt(split_text, limit=180),
            content=split_text,
            lexical_text=_build_lexical_text(title, section_path, split_text, imports, symbols),
            symbols=symbols,
            imports=imports,
            token_count=len(tokenize(split_text)),
            title=title,
        )
        chunks.append(chunk)

    return chunks or [_make_fallback_chunk(loaded, title, chunk_kind)]


def _chunk_notebook(loaded: LoadedSource, title: str, settings: Settings) -> list[ChunkDraft]:
    """Chunk Jupyter notebook with cell-aware splitting.

    Strategy: Group markdown context with code cells, then apply chunking
    when combined content exceeds chunk_size.
    """
    notebook = json.loads(loaded.content)
    cells = notebook.get("cells", [])
    chunks: list[ChunkDraft] = []
    heading = title
    markdown_context: list[str] = []
    code_cells: list[str] = []

    for cell in cells:
        source = "".join(cell.get("source", []))
        if cell.get("cell_type") == "markdown":
            new_heading = _extract_heading(source)
            if new_heading and code_cells:
                # Create chunk before heading change
                combined = "\n\n".join(markdown_context + code_cells)
                if len(tokenize(combined)) > settings.chunk_size:
                    # Split large content
                    splitter = RecursiveCharacterTextSplitter(
                        chunk_size=settings.chunk_size,
                        chunk_overlap=settings.chunk_overlap,
                    )
                    for split in splitter.split_text(combined):
                        chunks.append(_make_chunk(len(chunks), "mixed", heading, split, loaded.metadata.language, title))
                else:
                    chunks.append(_make_chunk(len(chunks), "mixed", heading, combined, loaded.metadata.language, title))
                code_cells = []
                markdown_context = []
            heading = new_heading or heading
            markdown_context.append(source)
        elif cell.get("cell_type") == "code" and source.strip():
            code_cells.append(source)

    # Final chunk for remaining content
    if code_cells or markdown_context:
        combined = "\n\n".join(markdown_context + code_cells)
        if len(tokenize(combined)) > settings.chunk_size:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
            )
            for split in splitter.split_text(combined):
                chunks.append(_make_chunk(len(chunks), "mixed", heading, split, loaded.metadata.language, title))
        else:
            chunks.append(_make_chunk(len(chunks), "mixed", heading, combined, loaded.metadata.language, title))

    return chunks or [_make_fallback_chunk(loaded, title, "doc")]


def _make_chunk(
    ordinal: int,
    chunk_kind: str,
    section_path: str,
    content: str,
    language: str,
    title: str,
) -> ChunkDraft:
    """Create a ChunkDraft from raw content."""
    symbols = sorted(set(_SYMBOL_RE.findall(content)))
    imports = _extract_imports(content, language)
    return ChunkDraft(
        ordinal=ordinal,
        chunk_kind=chunk_kind,
        section_path=section_path,
        summary=short_excerpt(content, limit=180),
        content=content,
        lexical_text=_build_lexical_text(title, section_path, content, imports, symbols),
        symbols=symbols,
        imports=imports,
        token_count=len(tokenize(content)),
        title=title,
    )


def _make_fallback_chunk(loaded: LoadedSource, title: str, chunk_kind: str) -> ChunkDraft:
    """Create single chunk when source is too small to split."""
    return _make_chunk(0, chunk_kind, title, loaded.content, loaded.metadata.language, title)


def _infer_section_path(content: str, chunk_kind: str) -> str:
    """Extract section path from chunk content."""
    heading = _extract_heading(content)
    if heading:
        return heading

    # For code, try to find first function/class name
    if chunk_kind == "code":
        match = _SYMBOL_RE.search(content)
        if match:
            return match.group(1)

    return ""


def _infer_title(loaded: LoadedSource) -> str:
    """Infer title from source URL or content."""
    path = Path(loaded.source_url.split("?")[0])
    heading = _extract_heading(loaded.content)
    return heading or path.name or loaded.metadata.source_ref


def _extract_heading(text: str) -> str | None:
    """Extract first markdown heading."""
    match = _HEADING_RE.search(text)
    return match.group(1).strip() if match else None


def _extract_imports(text: str, language: str) -> list[str]:
    """Extract import statements from code."""
    if language == "python":
        return sorted({left or right for left, right in _PY_IMPORT_RE.findall(text) if left or right})
    if language in {"typescript", "javascript"}:
        return sorted({item for item in _TS_IMPORT_RE.findall(text) if item})
    return []


def _build_lexical_text(
    title: str,
    section_path: str,
    content: str,
    imports: list[str],
    symbols: list[str],
) -> str:
    """Build lexical search text for FTS indexing."""
    parts = [title, section_path, short_excerpt(content, limit=180)]
    if imports:
        parts.append("imports: " + ", ".join(imports))
    if symbols:
        parts.append("symbols: " + ", ".join(symbols))
    parts.append(content)
    return "\n".join(part for part in parts if part)


def _build_catalog_text(loaded: LoadedSource, title: str, chunks: list[ChunkDraft]) -> str:
    """Build catalog text for document-level FTS."""
    parts = [
        title,
        loaded.metadata.vendor,
        loaded.metadata.framework,
        loaded.metadata.language,
        loaded.metadata.domain,
        loaded.metadata.subdomain,
        ", ".join(loaded.metadata.topics),
    ]
    parts.extend(chunk.summary for chunk in chunks[:4])
    return "\n".join(part for part in parts if part)