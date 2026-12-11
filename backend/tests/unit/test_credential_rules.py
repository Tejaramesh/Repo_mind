"""Credential filenames are listed as skipped and never opened (T095, US4 scenario 1, FR-011)."""

import builtins
from pathlib import Path

import pytest

from app.ingestion import discovery
from app.ingestion.secrets import is_credential_name

NAMES = [".env", ".env.local", "x.pem", "id_rsa", "id_rsa.pub", "credentials.json", "server.key"]


@pytest.mark.parametrize("name", NAMES)
def test_credential_names_match_case_insensitively(name: str) -> None:
    assert is_credential_name(name)
    assert is_credential_name(name.upper())


def test_ordinary_names_do_not_match() -> None:
    for name in ["main.py", "environment.py", "keyboard.py", "credentials.yaml"]:
        assert not is_credential_name(name)


def test_credential_file_is_skipped_without_open(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("x = 1\n", encoding="utf-8")
    for name in NAMES:
        (tmp_path / name).write_text("SECRET=1\n", encoding="utf-8")

    opened: list[str] = []
    real_open = builtins.open

    def spy(file, *args, **kwargs):
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy)
    result = discovery.discover(tmp_path)

    for name in NAMES:
        assert {"file_path": name, "reason": "credential_filename"} in result.skipped
        assert not any(name in path for path in opened), f"{name} was opened"
    assert [f.path for f in result.files] == ["app/main.py"]
