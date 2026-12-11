"""Local file references in HTML and CSS: script/img/source/iframe src, link href, CSS @import and url().

Only references to files inside the repository are followed. Absolute and protocol-relative URLs,
data: URIs, mailto:, and bare fragments are ignored. A reference starting with "/" is resolved from
the repository root, as a static site server would serve it. Unresolved references produce no edge.
"""

import posixpath
import re

HTML_REF = re.compile(
    r"""<(?:script|img|source|iframe)\b[^>]*?\bsrc\s*=\s*["']([^"']+)["']"""
    r"""|<link\b[^>]*?\bhref\s*=\s*["']([^"']+)["']""",
    re.IGNORECASE,
)
CSS_IMPORT = re.compile(r"""@import\s+(?:url\(\s*)?["']?([^"')\s;]+)""")
CSS_URL = re.compile(r"""url\(\s*["']?([^"')\s]+)["']?\s*\)""")
IGNORED_PREFIXES = ("http://", "https://", "//", "data:", "mailto:", "#", "javascript:")


def _resolve(importer: str, ref: str, files: set[str]) -> str | None:
    ref = ref.strip().split("#", 1)[0].split("?", 1)[0]
    if not ref or ref.startswith(IGNORED_PREFIXES):
        return None
    if ref.startswith("/"):
        target = posixpath.normpath(ref.lstrip("/"))
    else:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(importer), ref))
    if target.startswith("../") or target == "..":
        return None
    return target if target in files else None


def html_css_edges(importer: str, text: str, files: set[str]) -> set[tuple[str, str]]:
    refs: list[str] = []
    if importer.lower().endswith((".html", ".htm")):
        for match in HTML_REF.finditer(text):
            refs.append(match.group(1) or match.group(2))
    else:
        refs.extend(CSS_IMPORT.findall(text))
        refs.extend(CSS_URL.findall(text))
    edges: set[tuple[str, str]] = set()
    for ref in refs:
        target = _resolve(importer, ref, files)
        if target is not None and target != importer:
            edges.add((importer, target))
    return edges
