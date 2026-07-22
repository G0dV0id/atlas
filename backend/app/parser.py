"""
AST-based symbol extraction using Tree-sitter.

Theory recap (Section 1.3, Week 1 Phase 2):
We convert raw source text into a list of ExtractedSymbol objects — one
per function, class, or method. Each becomes one row in the `symbols`
table and, in Week 2, one embedded vector. The quality of THIS module
determines everything downstream: wrong extraction here means no amount
of embedding-model quality or vector-DB tuning can fix it later.

Every field access below (child_by_field_name calls, node type strings)
was verified against actual parses with tree-sitter 0.26.0 /
tree-sitter-python 0.25.0 / tree-sitter-javascript 0.25.0 /
tree-sitter-typescript 0.23.2 before being written here — not assumed
from memory of the grammars, since Tree-sitter grammar internals do shift
across versions and a "looks right" extractor that was never run against
a real tree is exactly the vibe-coding failure mode this project is
structured to avoid.

Python and JS/TS are walked separately because their ASTs are NOT
structurally symmetric:
  - Python has no dedicated "docstring" node — a docstring is just the
    first expression_statement > string in a block. JS/TS has no
    equivalent convention at the AST level (JSDoc comments live in a
    separate `comment` node, handled separately, see _extract_jsdoc).
  - JS/TS functions can appear as function_declaration, OR as an
    arrow_function assigned to a const (optionally wrapped in
    export_statement), OR as a method_definition inside a class_body.
    Python only has function_definition (used for both functions and
    methods — the only difference is nesting depth).
"""

from dataclasses import dataclass, field
from typing import Optional

import tree_sitter_python as tspython
import tree_sitter_javascript as tsjavascript
import tree_sitter_typescript as tstypescript
from tree_sitter import Language, Parser, Node


# --- Language / parser setup --------------------------------------------
# One Parser instance per language, reused across files. Parser objects
# are cheap to reuse sequentially (not thread-safe for concurrent parses,
# but our pipeline processes one file at a time).

_PY_LANGUAGE = Language(tspython.language())
_JS_LANGUAGE = Language(tsjavascript.language())
_TS_LANGUAGE = Language(tstypescript.language_typescript())

_PARSERS: dict[str, Parser] = {
    "python": Parser(_PY_LANGUAGE),
    "javascript": Parser(_JS_LANGUAGE),
    "typescript": Parser(_TS_LANGUAGE),
}


@dataclass
class ExtractedSymbol:
    symbol_type: str              # "function" | "class" | "method"
    name: str
    parent_class: Optional[str]
    start_line: int                # 1-indexed, inclusive
    end_line: int                  # 1-indexed, inclusive
    signature: Optional[str]
    docstring: Optional[str]
    source_code: str
    calls: list[str] = field(default_factory=list)


def _text(node: Node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _line_span(node: Node) -> tuple[int, int]:
    # tree-sitter points are 0-indexed rows; we store 1-indexed lines to
    # match how humans, editors, and GitHub refer to line numbers, since
    # this is what Week 3's citation rendering will display to the user.
    return node.start_point[0] + 1, node.end_point[0] + 1


def _find_calls(node: Node) -> list[str]:
    """
    Recursively finds every `call` node in a subtree and extracts the
    name of the thing being called.

    Confirmed behavior: a call like `helper(x)` has a `function` field
    that is an `identifier` node. A call like `obj.method(x)` has a
    `function` field that is an `attribute` node (Python) or
    `member_expression` node (JS/TS) — in both cases node.text gives us
    the full dotted/chained expression ("obj.method"), which is exactly
    what we want to store: enough to attempt cross-referencing later
    (Week 4 dead-code detection) without needing to resolve WHICH
    obj.method this actually is.
    """
    calls: list[str] = []
    if node.type in ("call", "call_expression"):
        fn_node = node.child_by_field_name("function")
        if fn_node is not None:
            calls.append(fn_node.text.decode("utf-8", errors="replace"))
    for child in node.children:
        calls.extend(_find_calls(child))
    return calls


# =========================================================================
# PYTHON WALKER
# =========================================================================

def _python_docstring(body_node: Node, source: bytes) -> Optional[str]:
    """A Python docstring is the first statement in a block, IF that
    statement is a bare string expression. Confirmed structure:
    block -> expression_statement -> string (as first child)."""
    if body_node.child_count == 0:
        return None
    first = body_node.children[0]
    if first.type == "expression_statement" and first.children and first.children[0].type == "string":
        raw = _text(first.children[0], source)
        # strip the triple-quote or single-quote delimiters for a clean value
        return raw.strip("\"'").strip()
    return None


def _python_signature(fn_node: Node, source: bytes) -> str:
    name = fn_node.child_by_field_name("name")
    params = fn_node.child_by_field_name("parameters")
    prefix = "async def" if fn_node.children[0].type == "async" else "def"
    name_text = name.text.decode() if name else "<anonymous>"
    params_text = params.text.decode() if params else "()"
    return f"{prefix} {name_text}{params_text}"


def _walk_python(root: Node, source: bytes) -> list[ExtractedSymbol]:
    symbols: list[ExtractedSymbol] = []

    def visit(node: Node, parent_class: Optional[str]):
        if node.type == "class_definition":
            name_node = node.child_by_field_name("name")
            class_name = name_node.text.decode() if name_node else "<anonymous>"
            body = node.child_by_field_name("body")
            start, end = _line_span(node)

            symbols.append(ExtractedSymbol(
                symbol_type="class",
                name=class_name,
                parent_class=None,
                start_line=start,
                end_line=end,
                signature=f"class {class_name}",
                docstring=_python_docstring(body, source) if body else None,
                source_code=_text(node, source),
                calls=[],  # a class node itself doesn't "call" — its methods do
            ))

            # Recurse into the class body so methods are extracted as
            # their own symbols, tagged with parent_class.
            if body:
                for child in body.children:
                    visit(child, parent_class=class_name)
            return  # don't fall through to generic recursion below

        if node.type == "function_definition":
            body = node.child_by_field_name("body")
            start, end = _line_span(node)
            name_node = node.child_by_field_name("name")
            fn_name = name_node.text.decode() if name_node else "<anonymous>"

            symbols.append(ExtractedSymbol(
                symbol_type="method" if parent_class else "function",
                name=fn_name,
                parent_class=parent_class,
                start_line=start,
                end_line=end,
                signature=_python_signature(node, source),
                docstring=_python_docstring(body, source) if body else None,
                source_code=_text(node, source),
                calls=_find_calls(body) if body else [],
            ))
            # Deliberately NOT recursing into a function's body looking
            # for nested function_definitions as separate top-level
            # symbols — a closure defined inside another function is
            # part of that function's implementation detail, not a
            # separately-citable unit. This is a judgment call; revisit
            # if you find real repos where nested helpers are large
            # enough to deserve their own chunk.
            return

        # Generic recursion for any other node type (module, if-blocks,
        # decorated_definition wrapping a function/class, etc.)
        for child in node.children:
            visit(child, parent_class)

    visit(root, parent_class=None)
    return symbols


# =========================================================================
# JAVASCRIPT / TYPESCRIPT WALKER
# =========================================================================

def _jsts_signature(name: str, params_node: Optional[Node], is_async: bool) -> str:
    prefix = "async function" if is_async else "function"
    params_text = params_node.text.decode() if params_node else "()"
    return f"{prefix} {name}{params_text}"


def _jsts_leading_comment_docstring(node: Node, source: bytes) -> Optional[str]:
    """
    JS/TS has no docstring convention at the AST level — JSDoc comments
    are separate `comment` nodes immediately preceding the function/class
    node as a PREVIOUS SIBLING, not a child. We check the previous sibling
    and, if it's a comment starting with '/**' (JSDoc convention), use it.
    This is a heuristic (comment proximity), not a grammar guarantee —
    flag this as a known limitation rather than treating it as certain.
    """
    prev = node.prev_sibling
    if prev is not None and prev.type == "comment":
        text = _text(prev, source)
        if text.startswith("/**"):
            return text
    return None


def _walk_jsts(root: Node, source: bytes) -> list[ExtractedSymbol]:
    symbols: list[ExtractedSymbol] = []

    def handle_function_declaration(node: Node, parent_class: Optional[str]):
        name_node = node.child_by_field_name("name")
        params_node = node.child_by_field_name("parameters")
        body_node = node.child_by_field_name("body")
        fn_name = name_node.text.decode() if name_node else "<anonymous>"
        is_async = any(c.type == "async" for c in node.children)
        start, end = _line_span(node)

        symbols.append(ExtractedSymbol(
            symbol_type="method" if parent_class else "function",
            name=fn_name,
            parent_class=parent_class,
            start_line=start,
            end_line=end,
            signature=_jsts_signature(fn_name, params_node, is_async),
            docstring=_jsts_leading_comment_docstring(node, source),
            source_code=_text(node, source),
            calls=_find_calls(body_node) if body_node else [],
        ))

    def handle_arrow_via_variable_declarator(vd_node: Node, parent_class: Optional[str], export_wrapped_node: Node):
        """
        Handles: const foo = (x) => { ... }
        Confirmed structure: variable_declarator has fields 'name' and
        'value'; when 'value' is an arrow_function, we treat it as a
        function symbol named after the variable.
        """
        name_node = vd_node.child_by_field_name("name")
        value_node = vd_node.child_by_field_name("value")
        if value_node is None or value_node.type != "arrow_function":
            return
        fn_name = name_node.text.decode() if name_node else "<anonymous>"
        params_node = value_node.child_by_field_name("parameters")
        body_node = value_node.child_by_field_name("body")
        is_async = any(c.type == "async" for c in value_node.children)
        # use the OUTER node's span (export_statement or lexical_declaration)
        # so the stored source includes "export const ..." not just the
        # bare arrow function expression — more useful for citations.
        start, end = _line_span(export_wrapped_node)

        symbols.append(ExtractedSymbol(
            symbol_type="method" if parent_class else "function",
            name=fn_name,
            parent_class=parent_class,
            start_line=start,
            end_line=end,
            signature=_jsts_signature(fn_name, params_node, is_async),
            docstring=_jsts_leading_comment_docstring(export_wrapped_node, source),
            source_code=_text(export_wrapped_node, source),
            calls=_find_calls(body_node) if body_node else [],
        ))

    def handle_class_declaration(node: Node):
        name_node = node.child_by_field_name("name")
        class_name = name_node.text.decode() if name_node else "<anonymous>"
        body_node = node.child_by_field_name("body")
        start, end = _line_span(node)

        symbols.append(ExtractedSymbol(
            symbol_type="class",
            name=class_name,
            parent_class=None,
            start_line=start,
            end_line=end,
            signature=f"class {class_name}",
            docstring=_jsts_leading_comment_docstring(node, source),
            source_code=_text(node, source),
            calls=[],
        ))

        if body_node:
            for member in body_node.children:
                if member.type == "method_definition":
                    handle_function_declaration_like_method(member, class_name)

    def handle_function_declaration_like_method(node: Node, parent_class: str):
        # method_definition has the same field names as a function:
        # 'name' (property_identifier), 'parameters', 'body'
        name_node = node.child_by_field_name("name")
        params_node = node.child_by_field_name("parameters")
        body_node = node.child_by_field_name("body")
        fn_name = name_node.text.decode() if name_node else "<anonymous>"
        is_async = any(c.type == "async" for c in node.children)
        is_static = any(c.type == "static" for c in node.children)
        start, end = _line_span(node)

        prefix_parts = []
        if is_static:
            prefix_parts.append("static")
        if is_async:
            prefix_parts.append("async")
        params_text = params_node.text.decode() if params_node else "()"
        signature = " ".join(prefix_parts + [f"{fn_name}{params_text}"])

        symbols.append(ExtractedSymbol(
            symbol_type="method",
            name=fn_name,
            parent_class=parent_class,
            start_line=start,
            end_line=end,
            signature=signature,
            docstring=_jsts_leading_comment_docstring(node, source),
            source_code=_text(node, source),
            calls=_find_calls(body_node) if body_node else [],
        ))

    def visit(node: Node, parent_class: Optional[str]):
        if node.type == "function_declaration":
            handle_function_declaration(node, parent_class)
            return  # function bodies' nested functions: same judgment call as Python

        if node.type == "class_declaration":
            handle_class_declaration(node)
            return  # class body already fully handled above

        if node.type in ("lexical_declaration", "variable_declaration"):
            # Could be `const foo = (x) => {...}` possibly wrapped in
            # export_statement (handled by checking parent at call site
            # below via export_statement branch). Handle the bare case
            # here: walk each declarator, check if its value is an
            # arrow_function.
            for declarator in node.children:
                if declarator.type == "variable_declarator":
                    handle_arrow_via_variable_declarator(declarator, parent_class, node)
            return

        if node.type == "export_statement":
            decl = node.child_by_field_name("declaration")
            if decl is not None and decl.type in ("lexical_declaration", "variable_declaration"):
                for declarator in decl.children:
                    if declarator.type == "variable_declarator":
                        # pass the export_statement itself as the span source
                        # so "export const ..." is captured in source_code
                        handle_arrow_via_variable_declarator(declarator, parent_class, node)
                return
            if decl is not None and decl.type == "function_declaration":
                handle_function_declaration(decl, parent_class)
                return
            if decl is not None and decl.type == "class_declaration":
                handle_class_declaration(decl)
                return
            # export of something else (e.g. `export default X`) — recurse generically
            for child in node.children:
                visit(child, parent_class)
            return

        for child in node.children:
            visit(child, parent_class)

    visit(root, parent_class=None)
    return symbols


# =========================================================================
# PUBLIC ENTRY POINT
# =========================================================================

def extract_symbols(source_code: str, language: str) -> list[ExtractedSymbol]:
    """
    Parses source_code and returns every extracted function/class/method.

    Raises ValueError for unsupported languages — fail loudly here rather
    than silently returning an empty list, since a silent empty list
    looks identical to "this file genuinely has no functions," which is a
    much harder bug to notice later.
    """
    if language not in _PARSERS:
        raise ValueError(f"Unsupported language for parsing: {language}")

    source_bytes = source_code.encode("utf-8")
    tree = _PARSERS[language].parse(source_bytes)

    if language == "python":
        return _walk_python(tree.root_node, source_bytes)
    else:  # javascript or typescript share a walker — same grammar shape
        return _walk_jsts(tree.root_node, source_bytes)
