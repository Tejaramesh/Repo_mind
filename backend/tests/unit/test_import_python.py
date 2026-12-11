"""Python import resolution (T109, FR-019)."""

from app.ingestion.imports.python import python_edges

FILES = {
    "pkg/__init__.py",
    "pkg/core.py",
    "pkg/sub/__init__.py",
    "pkg/sub/leaf.py",
    "pkg/util.py",
    "app.py",
}


def test_absolute_from_import_resolves_to_module_file() -> None:
    edges = python_edges("app.py", "from pkg.core import core\n", FILES)
    assert ("app.py", "pkg/core.py") in edges


def test_plain_import_resolves_package_init() -> None:
    edges = python_edges("app.py", "import pkg.sub\n", FILES)
    assert ("app.py", "pkg/sub/__init__.py") in edges


def test_relative_import_one_level_is_same_package() -> None:
    edges = python_edges("pkg/core.py", "from . import util\n", FILES)
    assert ("pkg/core.py", "pkg/util.py") in edges


def test_relative_import_two_levels_climbs_a_directory() -> None:
    edges = python_edges("pkg/sub/leaf.py", "from ..util import x\n", FILES)
    assert ("pkg/sub/leaf.py", "pkg/util.py") in edges


def test_stdlib_and_third_party_produce_no_edges() -> None:
    src = "import os\nimport requests\nfrom collections import deque\n"
    assert python_edges("app.py", src, FILES) == set()


def test_syntax_error_produces_no_edges() -> None:
    assert python_edges("app.py", "from pkg import (\n", FILES) == set()
