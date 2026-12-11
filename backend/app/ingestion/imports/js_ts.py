"""JavaScript and TypeScript import edges (T116) using tree-sitter.

Kinds: static (import ... from, export ... from), dynamic (import() and require() with a literal string),
alias (a tsconfig paths match). Relative specifiers are probed with .ts and .js, then /index.ts and
/index.js. A non-literal dynamic import produces no edge.
"""

import posixpath

from app.ingestion.chunking.js_ts_tree_sitter import _JS, _TS

PROBE = (".ts", ".js", "/index.ts", "/index.js")


def _literal(node) -> str | None:
    if node is None or node.type != "string":
        return None
    raw = node.text.decode("utf-8")
    return raw[1:-1] if len(raw) >= 2 else None


def _probe(base: str, files: set[str]) -> str | None:
    if base in files:
        return base
    for suffix in PROBE:
        if base + suffix in files:
            return base + suffix
    return None


def _resolve_alias(spec: str, paths: dict[str, list[str]], files: set[str]) -> str | None:
    for pattern, targets in paths.items():
        if pattern.endswith("/*") and spec.startswith(pattern[:-1]):
            tail = spec[len(pattern) - 1 :]
            for target in targets:
                if target.endswith("/*"):
                    found = _probe(target[:-1] + tail, files)
                    if found:
                        return found
        elif pattern == spec:
            for target in targets:
                found = _probe(target, files)
                if found:
                    return found
    return None


def js_ts_edges(
    importer: str,
    text: str,
    files: set[str],
    paths: dict[str, list[str]],
    is_typescript: bool,
) -> set[tuple[str, str, str]]:
    parser = _TS if is_typescript else _JS
    tree = parser.parse(text.encode("utf-8"))
    found: set[tuple[str, str, str]] = set()
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        stack.extend(node.children)
        kind = None
        spec = None
        if node.type in ("import_statement", "export_statement"):
            spec = _literal(node.child_by_field_name("source"))
            kind = "static"
        elif node.type == "call_expression":
            fn = node.child_by_field_name("function")
            args = node.child_by_field_name("arguments")
            is_dynamic_import = fn is not None and fn.type == "import"
            is_require = fn is not None and fn.type == "identifier" and fn.text == b"require"
            if (
                (is_dynamic_import or is_require)
                and args is not None
                and args.named_child_count >= 1
            ):
                spec = _literal(args.named_children[0])
                kind = "dynamic"
        if spec is None or kind is None:
            continue
        if spec.startswith("."):
            target = _probe(
                posixpath.normpath(posixpath.join(posixpath.dirname(importer), spec)), files
            )
            edge_kind = kind
        else:
            target = _resolve_alias(spec, paths, files)
            edge_kind = "alias" if target else kind
        if target and target != importer:
            found.add((importer, target, edge_kind))
    return found
