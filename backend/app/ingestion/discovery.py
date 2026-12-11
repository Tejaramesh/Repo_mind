"""File discovery and limits (T066, FR-009, FR-010, FR-014, research R8, R9).

Walks the clone with os.scandir. Symlinks are recorded as skipped and never followed. Files over the
per-file limit are skipped. Repository-wide limits refuse the whole job.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from app.config import MAX_FILE_BYTES, MAX_INDEXABLE_FILES, MAX_REPO_BYTES
from app.ingestion.secrets import is_credential_name

# Every text file is indexed except these. Binary media, archives, compiled output, and fonts have
# no searchable text. Lockfiles are machine-generated and mostly noise. Undecodable or NUL-containing
# files are skipped as `unreadable` or `binary` below.
EXCLUDED_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".bmp",
    ".ico",
    ".webp",
    ".tiff",
    ".psd",
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".zip",
    ".gz",
    ".tgz",
    ".tar",
    ".rar",
    ".7z",
    ".bz2",
    ".xz",
    ".jar",
    ".war",
    ".whl",
    ".egg",
    ".class",
    ".pyc",
    ".pyo",
    ".so",
    ".dll",
    ".dylib",
    ".exe",
    ".bin",
    ".o",
    ".a",
    ".obj",
    ".wasm",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".eot",
    ".mp3",
    ".mp4",
    ".mov",
    ".avi",
    ".wav",
    ".ogg",
    ".webm",
    ".flac",
    ".mkv",
    ".sqlite",
    ".db",
    ".pkl",
    ".npy",
    ".npz",
    ".parquet",
    ".h5",
    ".onnx",
}
EXCLUDED_NAMES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "Cargo.lock",
    "Gemfile.lock",
    "composer.lock",
    "go.sum",
}
EXCLUDED_DIRS = {
    "node_modules",
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
}
ROOT_EXCLUDED_DIRS = {"storage"}


class DiscoveryRefused(Exception):
    """The repository as a whole cannot be indexed. The message is a fixed reason code."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class SourceFile:
    path: str  # repository-relative, forward slashes
    text: str


@dataclass
class DiscoveryResult:
    files: list[SourceFile] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)


def _skip(result: DiscoveryResult, rel: str, reason: str) -> None:
    result.skipped.append({"file_path": rel, "reason": reason})


def _is_excluded_dir(path: Path, name: str, is_root: bool) -> bool:
    if name in EXCLUDED_DIRS:
        return True
    if is_root and name in ROOT_EXCLUDED_DIRS:
        return True
    return (path / "pyvenv.cfg").exists()


def clone_size_bytes(root: Path) -> int:
    total = 0
    for dirpath, _dirnames, filenames in os.walk(root, followlinks=False):
        for name in filenames:
            full = Path(dirpath) / name
            try:
                if not full.is_symlink():
                    total += full.stat().st_size
            except OSError:
                continue
    return total


def discover(root: Path) -> DiscoveryResult:
    if clone_size_bytes(root) > MAX_REPO_BYTES:
        raise DiscoveryRefused("repo_too_large")

    result = DiscoveryResult()
    root_resolved = root.resolve()
    stack: list[tuple[Path, bool]] = [(root, True)]
    while stack:
        current, is_root = stack.pop()
        with os.scandir(current) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                full = Path(entry.path)
                rel = full.relative_to(root).as_posix()
                if entry.is_symlink():
                    _skip(result, rel, "symlink")
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if not _is_excluded_dir(full, entry.name, is_root=is_root and current == root):
                        stack.append((full, False))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                # Credential names are checked before any open call (FR-011, T095).
                if is_credential_name(entry.name):
                    _skip(result, rel, "credential_filename")
                    continue
                if (
                    full.resolve().parent != root_resolved
                    and root_resolved not in full.resolve().parents
                ):
                    _skip(result, rel, "symlink")
                    continue
                if entry.name in EXCLUDED_NAMES or full.suffix.lower() in EXCLUDED_SUFFIXES:
                    continue
                if entry.stat(follow_symlinks=False).st_size > MAX_FILE_BYTES:
                    _skip(result, rel, "file_too_large")
                    continue
                data = full.read_bytes()
                if b"\x00" in data:
                    _skip(result, rel, "binary")
                    continue
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    _skip(result, rel, "unreadable")
                    continue
                result.files.append(SourceFile(path=rel, text=text))

    if len(result.files) > MAX_INDEXABLE_FILES:
        raise DiscoveryRefused("repo_too_many_files")
    if not result.files:
        raise DiscoveryRefused("no_indexable_files")
    result.files.sort(key=lambda f: f.path)
    return result
