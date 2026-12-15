"""Only app/db/access.py (and migrations and models) may touch owner-scoped tables (T092, constitution I).

Also checks that services and routes import data access only through access.py (T093).
"""

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
ALLOWED = {APP / "db" / "access.py", APP / "db" / "models.py", APP / "db" / "session.py"}
OWNER_TABLES = {
    "repositories",
    "chunks",
    "staging_chunks",
    "dependency_links",
    "staging_dependency_links",
    "index_jobs",
    "api_tokens",
    "conversations",
    "conversation_turns",
}
# A SQL keyword directly before an owner table name (FROM chunks, INTO chunks, UPDATE repositories...).
SQL_TABLE_REF = re.compile(
    r"\b(FROM|INTO|JOIN|UPDATE)\s+(" + "|".join(OWNER_TABLES) + r")\b", re.IGNORECASE
)


def _python_files():
    for path in APP.rglob("*.py"):
        if "migrations" in path.parts:
            continue
        yield path


def test_no_owner_table_sql_outside_access_module() -> None:
    offenders = []
    for path in _python_files():
        if path in ALLOWED:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if SQL_TABLE_REF.search(node.value):
                    offenders.append(f"{path.relative_to(APP.parent)}:{node.lineno}")
            if isinstance(node, ast.Attribute) and node.attr in OWNER_TABLES:
                offenders.append(f"{path.relative_to(APP.parent)}:{node.lineno}")
    assert offenders == [], f"owner-table SQL outside access.py: {offenders}"


def test_services_and_routes_import_data_only_through_access() -> None:
    offenders = []
    for path in list((APP / "services").rglob("*.py")) + list(
        (APP / "api" / "routes").rglob("*.py")
    ):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in (
                "app.db.models",
                "app.db.session",
            ):
                offenders.append(f"{path.relative_to(APP.parent)}:{node.lineno}")
    assert offenders == [], f"services or routes import the database layer directly: {offenders}"
