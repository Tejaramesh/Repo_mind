"""Discovery rules and limits (T066a, FR-009, FR-010, FR-014, SC-017 to SC-019)."""

import os
from pathlib import Path

import pytest

from app.config import MAX_FILE_BYTES
from app.ingestion import discovery
from app.ingestion.discovery import DiscoveryRefused, discover


def _write(root: Path, rel: str, data: bytes | str = "x = 1\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_bytes(data)


def test_excluded_folders_are_skipped(tmp_path: Path) -> None:
    _write(tmp_path, "app/keep.py")
    for folder in ["node_modules", ".git", "__pycache__", ".venv", "venv", ".tox", ".mypy_cache"]:
        _write(tmp_path, f"{folder}/inside.py")
    _write(tmp_path, "custom_env/pyvenv.cfg", "home = /usr\n")
    _write(tmp_path, "custom_env/lib.py")
    _write(tmp_path, "storage/data.json", "{}")
    result = discover(tmp_path)
    paths = [f.path for f in result.files]
    assert paths == ["app/keep.py"]


def test_text_files_of_any_type_are_included(tmp_path: Path) -> None:
    for name in [
        "a.py",
        "b.ts",
        "c.md",
        "d.json",
        "e.yaml",
        "f.yml",
        "g.html",
        "h.css",
        "i.txt",
        "j.jsx",
        "Dockerfile",
        "k.toml",
    ]:
        _write(tmp_path, name)
    result = discover(tmp_path)
    assert sorted(f.path for f in result.files) == sorted(
        [
            "a.py",
            "b.ts",
            "c.md",
            "d.json",
            "e.yaml",
            "f.yml",
            "g.html",
            "h.css",
            "i.txt",
            "j.jsx",
            "Dockerfile",
            "k.toml",
        ]
    )


def test_binary_media_archives_and_compiled_files_are_excluded(tmp_path: Path) -> None:
    _write(tmp_path, "keep.py")
    for name in [
        "g.exe",
        "h.png",
        "logo.jpg",
        "doc.pdf",
        "bundle.zip",
        "lib.so",
        "font.woff2",
        "x.pyc",
        "song.mp3",
    ]:
        _write(tmp_path, name, b"\x89PNG\x00\x01")
    result = discover(tmp_path)
    assert [f.path for f in result.files] == ["keep.py"]


def test_lockfiles_are_excluded(tmp_path: Path) -> None:
    _write(tmp_path, "keep.py")
    for name in ["package-lock.json", "yarn.lock", "uv.lock", "go.sum"]:
        _write(tmp_path, name, "{}")
    result = discover(tmp_path)
    assert [f.path for f in result.files] == ["keep.py"]


def test_file_with_nul_bytes_is_skipped_as_binary(tmp_path: Path) -> None:
    _write(tmp_path, "ok.py")
    _write(tmp_path, "data.dat", b"plain text\x00more")
    result = discover(tmp_path)
    assert [f.path for f in result.files] == ["ok.py"]
    assert {"file_path": "data.dat", "reason": "binary"} in result.skipped


def test_oversized_file_is_skipped_and_rest_indexes(tmp_path: Path) -> None:
    _write(tmp_path, "small.py")
    _write(tmp_path, "huge.py", "a" * (MAX_FILE_BYTES + 1))
    result = discover(tmp_path)
    assert [f.path for f in result.files] == ["small.py"]
    assert {"file_path": "huge.py", "reason": "file_too_large"} in result.skipped


def test_undecodable_file_is_skipped_as_unreadable(tmp_path: Path) -> None:
    _write(tmp_path, "ok.py")
    _write(tmp_path, "bad.py", b"\xff\xfe bad")
    result = discover(tmp_path)
    assert {"file_path": "bad.py", "reason": "unreadable"} in result.skipped


def test_symlink_is_skipped_and_never_followed(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside_secret.py"
    outside.write_text("SECRET = 1\n", encoding="utf-8")
    try:
        _write(tmp_path, "ok.py")
        os.symlink(outside, tmp_path / "link.py")
        result = discover(tmp_path)
        assert [f.path for f in result.files] == ["ok.py"]
        assert {"file_path": "link.py", "reason": "symlink"} in result.skipped
    finally:
        outside.unlink(missing_ok=True)


def test_more_than_limit_refuses_the_job(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(discovery, "MAX_INDEXABLE_FILES", 3)
    for i in range(4):
        _write(tmp_path, f"m{i}.py")
    with pytest.raises(DiscoveryRefused) as exc:
        discover(tmp_path)
    assert exc.value.reason == "repo_too_many_files"


def test_clone_over_size_limit_refuses_the_job(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(discovery, "MAX_REPO_BYTES", 10)
    _write(tmp_path, "big.py", "x" * 100)
    with pytest.raises(DiscoveryRefused) as exc:
        discover(tmp_path)
    assert exc.value.reason == "repo_too_large"


def test_no_indexable_files_refuses_the_job(tmp_path: Path) -> None:
    _write(tmp_path, "image.png", b"\x89PNG")
    _write(tmp_path, "package-lock.json", "{}")
    with pytest.raises(DiscoveryRefused) as exc:
        discover(tmp_path)
    assert exc.value.reason == "no_indexable_files"
