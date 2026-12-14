"""Run one indexing job (T071): clone, discover, chunk, embed, stage, publish.

Every failure path ends with cleanup_failed_job and a fixed reason code. Exception messages are never
stored or logged (FR-013). The clone directory is removed by clone_to_tempdir on every path.
"""

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.config import MAX_JOB_ATTEMPTS  # noqa: F401  (kept for the claim contract)
from app.db import access
from app.ingestion.chunking import chunk_file
from app.ingestion.clone import clone_to_tempdir
from app.ingestion.discovery import DiscoveryRefused, discover
from app.ingestion.secrets import scan_text
from app.observability.hashing import owner_hash
from app.observability.logging import log_event, log_exception

EMBED_BATCH = 64


class EmbeddingFailed(Exception):
    pass


class CloneFailed(Exception):
    pass


@dataclass
class JobOutcome:
    status: str  # "done" or "failed"
    reason: str | None = None
    files_indexed: int = 0


def _import_links(owner_id: str, repo_id: uuid.UUID, job_id: uuid.UUID, files) -> list[dict]:
    """Build dependency edges (T118, FR-019). Python, JS/TS, HTML/CSS, and Java use import syntax; every other text file uses name references (FR-020)."""
    from app.ingestion.imports.html_css import html_css_edges
    from app.ingestion.imports.java_refs import basename_index, java_edges, reference_edges
    from app.ingestion.imports.js_ts import js_ts_edges
    from app.ingestion.imports.python import python_edges
    from app.ingestion.imports.tsconfig import read_path_config

    names = {f.path for f in files}
    basenames = basename_index(names)
    tsconfig = next((f.text for f in files if f.path == "tsconfig.json"), "")
    _base, paths = read_path_config(tsconfig) if tsconfig else (None, {})
    seen: set[tuple[str, str, str]] = set()
    for source in files:
        suffix = PurePosixPath(source.path).suffix.lower()
        if suffix == ".py":
            seen |= {(a, b, "static") for a, b in python_edges(source.path, source.text, names)}
        elif suffix in (".js", ".ts"):
            seen |= js_ts_edges(source.path, source.text, names, paths, suffix == ".ts")
        elif suffix in (".html", ".htm", ".css"):
            seen |= {(a, b, "static") for a, b in html_css_edges(source.path, source.text, names)}
        elif suffix == ".java":
            seen |= {(a, b, "static") for a, b in java_edges(source.path, source.text, names)}
        else:
            seen |= {
                (a, b, "static") for a, b in reference_edges(source.path, source.text, basenames)
            }
    return [
        {
            "from_path": a,
            "to_path": b,
            "kind": kind,
            "owner_id": owner_id,
            "repo_id": repo_id,
            "job_id": job_id,
        }
        for a, b, kind in sorted(seen)
    ]


def _head_sha(root: Path) -> str | None:
    """Commit SHA of the clone, via GitPython (no subprocess). None when the clone has no .git."""
    if not (root / ".git").exists():
        return None
    try:
        from git import Repo

        return Repo(root).head.commit.hexsha
    except Exception:  # noqa: BLE001 - a missing SHA is recorded as None, never fatal
        return None


def run_job(
    job: dict,
    providers,
    *,
    heartbeat: Callable[[], None] | None = None,
) -> JobOutcome:
    owner_id: str = job["owner_id"]
    repo_id: uuid.UUID = job["repo_id"]
    job_id: uuid.UUID = job["job_id"]
    beat = heartbeat or (lambda: None)
    started = time.monotonic()
    stage = "clone"
    owner_key = owner_hash(owner_id)

    repo = access.get_repository(owner_id, repo_id)
    if repo is None:
        access.cleanup_failed_job(owner_id, repo_id, job_id, "repo_deleted")
        return JobOutcome("failed", "repo_deleted")

    try:
        access.set_job_stage(owner_id, repo_id, job_id, stage)
        with clone_to_tempdir(providers.cloner, repo["source_url"]) as root:
            stage = "discover"
            access.set_job_stage(owner_id, repo_id, job_id, stage)
            discovery = discover(root)
            commit = _head_sha(root)

            stage = "scan"
            access.set_job_stage(owner_id, repo_id, job_id, stage)
            kept = []
            for source in discovery.files:
                if scan_text(source.text):
                    discovery.skipped.append(
                        {"file_path": source.path, "reason": "secret_detected"}
                    )
                else:
                    kept.append(source)
            discovery.files = kept
            if not kept:
                raise DiscoveryRefused("no_indexable_files")

            stage = "links"
            access.set_job_stage(owner_id, repo_id, job_id, stage)
            link_rows = _import_links(owner_id, repo_id, job_id, discovery.files)

            stage = "chunk"
            access.set_job_stage(owner_id, repo_id, job_id, stage)
            pieces = []
            for source in discovery.files:
                for piece in chunk_file(source.path, source.text):
                    pieces.append((source.path, piece))
            beat()

            stage = "embed"
            access.set_job_stage(owner_id, repo_id, job_id, stage)
            rows: list[dict] = []
            tokens = 0
            requests = 0
            access.set_job_progress(owner_id, repo_id, job_id, 0, len(pieces))
            for start in range(0, len(pieces), EMBED_BATCH):
                # Stop at once if the repository was deleted while this job was embedding.
                access.assert_job_active(owner_id, repo_id, job_id)
                batch = pieces[start : start + EMBED_BATCH]
                vectors, batch_tokens = providers.embedding.embed_documents(
                    [p.content for _, p in batch]
                )
                requests += 1
                tokens += batch_tokens
                access.set_job_progress(
                    owner_id, repo_id, job_id, start + len(batch), len(pieces)
                )
                for (path, piece), vector in zip(batch, vectors, strict=True):
                    rows.append(
                        {
                            "file_path": path,
                            "start_line": piece.start_line,
                            "end_line": piece.end_line,
                            "content": piece.content,
                            "embedding": vector,
                            "commit_sha": commit,
                        }
                    )
                beat()

            stage = "publish"
            access.set_job_stage(owner_id, repo_id, job_id, stage)
            usage = {
                "embedding_tokens": tokens,
                "embedding_requests": requests,
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
            # A deletion during embedding removes the repository row. Check before staging (T103).
            if access.get_repository(owner_id, repo_id) is None:
                raise access.RepoGone("repo_deleted")
            access.write_staging_links(owner_id, repo_id, job_id, link_rows)
            access.write_staging_chunks(owner_id, repo_id, job_id, rows)
            access.publish_job(
                owner_id,
                repo_id,
                job_id,
                summary={"files_indexed": len(discovery.files), "skipped": discovery.skipped},
                usage=usage,
                commit_sha=commit,
                file_count=len(discovery.files),
            )
    except DiscoveryRefused as exc:
        reason = exc.reason
    except access.RepoGone:
        reason = "repo_deleted"
    except Exception as exc:  # noqa: BLE001 - every failure must end in a fixed reason code
        reason = {"clone": "clone_failed", "embed": "embedding_failed"}.get(stage, "internal_error")
        log_exception(
            "ingest_job",
            exc,
            owner_hash=owner_key,
            repo_id=str(repo_id),
            job_id=str(job_id),
            duration_ms=int((time.monotonic() - started) * 1000),
        )
    else:
        log_event(
            "ingest_job",
            outcome="done",
            duration_ms=usage["duration_ms"],
            owner_hash=owner_key,
            repo_id=str(repo_id),
            job_id=str(job_id),
            usage=usage,
        )
        return JobOutcome("done", None, len(discovery.files))

    access.cleanup_failed_job(owner_id, repo_id, job_id, reason)
    log_event(
        "ingest_job",
        outcome="failed",
        duration_ms=int((time.monotonic() - started) * 1000),
        owner_hash=owner_key,
        repo_id=str(repo_id),
        job_id=str(job_id),
        reason=reason,
    )
    return JobOutcome("failed", reason)
