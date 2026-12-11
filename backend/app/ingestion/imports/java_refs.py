"""Java imports and file-name references, for impact on every indexed file.

java_edges: `import a.b.C;` and `import static a.b.C.m;` resolve to the indexed file whose path ends with
a/b/C.java. Wildcard imports (a.b.*) and imports of classes outside the repo produce no edge.

reference_edges: for file types without an import syntax (XML, JSON, YAML, Markdown, properties, ...),
an edge exists when the importing file's text contains another indexed file's exact name as a token,
such as "pom.xml" or "application.yml". This is a text reference, not a proven dependency, and the impact
scope note says so. Names shorter than 4 characters are ignored to limit noise.
"""

import re

IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;", re.MULTILINE)
TOKEN = re.compile(r"[\w.\-]+")
MIN_REFERENCE_NAME = 4


def _java_suffix_index(files: set[str]) -> dict[str, str]:
    """Map every trailing dotted-path form of each Java class to its file path.

    For src/main/java/com/api/Foo.java the keys include "com/api/Foo", "api/Foo", and "Foo".
    """
    index: dict[str, str] = {}
    for path in files:
        if not path.endswith(".java"):
            continue
        parts = path[: -len(".java")].split("/")
        for start in range(len(parts)):
            index.setdefault("/".join(parts[start:]), path)
    return index


def java_edges(importer: str, text: str, files: set[str]) -> set[tuple[str, str]]:
    index = _java_suffix_index(files)
    edges: set[tuple[str, str]] = set()
    for match in IMPORT.finditer(text):
        dotted = match.group(1)
        parts = dotted.split(".")
        # A static member import (a.b.C.method) names a member of class a.b.C, so also try the prefix.
        for end in (len(parts), len(parts) - 1):
            if end < 1:
                continue
            target = index.get("/".join(parts[:end]))
            if target is not None and target != importer:
                edges.add((importer, target))
                break
    return edges


def reference_edges(importer: str, text: str, names: dict[str, list[str]]) -> set[tuple[str, str]]:
    """names maps an indexed file's basename to every indexed path with that basename."""
    edges: set[tuple[str, str]] = set()
    own = importer.rsplit("/", 1)[-1]
    for token in set(TOKEN.findall(text)):
        if len(token) < MIN_REFERENCE_NAME or token == own:
            continue
        for target in names.get(token, ()):
            if target != importer:
                edges.add((importer, target))
    return edges


def basename_index(files: set[str]) -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for path in files:
        index.setdefault(path.rsplit("/", 1)[-1], []).append(path)
    return index
