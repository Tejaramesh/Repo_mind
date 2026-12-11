"""Python import edges (T115): ast Import and ImportFrom, resolved inside the repository.

Only names that resolve to a file in the repository produce an edge. Standard library and third-party
imports produce none. Edges are kind "static".
"""

import ast
from pathlib import PurePosixPath


def _candidates(module_path: str) -> list[str]:
    """Files that a module path (slash-separated, no extension) may name."""
    if not module_path:
        return ["__init__.py"]
    return [f"{module_path}.py", f"{module_path}/__init__.py"]


def python_edges(importer: str, text: str, files: set[str]) -> set[tuple[str, str]]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set()
    edges: set[tuple[str, str]] = set()

    def add(module_path: str) -> None:
        for candidate in _candidates(module_path):
            if candidate in files:
                edges.add((importer, candidate))
                return

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                add(alias.name.replace(".", "/"))
        elif isinstance(node, ast.ImportFrom):
            module = (node.module or "").replace(".", "/")
            if node.level:
                # One level is the importer's own package; each extra dot climbs one directory.
                base = PurePosixPath(importer).parent
                for _ in range(node.level - 1):
                    base = base.parent
                base_str = "" if str(base) == "." else str(base)
                module_path = "/".join(p for p in (base_str, module) if p)
            else:
                module_path = module
            add(module_path)
            for alias in node.names:
                add("/".join(p for p in (module_path, alias.name) if p))
    return edges
