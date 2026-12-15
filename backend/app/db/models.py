"""SQLAlchemy Core table definitions, exactly as in specs/001-repomind-mvp/data-model.md (T025)."""

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.config import EMBEDDING_DIM

metadata = MetaData()

JOB_STATUS = Enum("queued", "running", "done", "failed", name="job_status", create_type=False)
LINK_KIND = Enum("static", "dynamic", "alias", name="link_kind", create_type=False)


def _ts(name: str, **kwargs):
    return Column(name, DateTime(timezone=True), **kwargs)


users = Table(
    "users",
    metadata,
    Column("owner_id", Text, primary_key=True),
    Column("github_login", Text, nullable=False),
    _ts("created_at", server_default=func.now(), nullable=False),
    _ts("last_seen_at", server_default=func.now(), nullable=False),
)

repositories = Table(
    "repositories",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("owner_id", Text, ForeignKey("users.owner_id"), nullable=False),
    Column("source_url", Text, nullable=False),
    Column("github_owner", Text, nullable=False),
    Column("github_name", Text, nullable=False),
    Column("repo_key", Text, nullable=False),
    Column("has_complete_index", Boolean, nullable=False, server_default=text("false")),
    Column("active_job_id", UUID(as_uuid=True), nullable=True),
    Column("indexed_commit_sha", Text, nullable=True),
    _ts("indexed_at", nullable=True),
    Column("file_count", Integer, nullable=True),
    _ts("created_at", server_default=func.now(), nullable=False),
    _ts("updated_at", server_default=func.now(), nullable=False),
    UniqueConstraint("owner_id", "repo_key", name="uq_repositories_owner_key"),
)

index_jobs = Table(
    "index_jobs",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("owner_id", Text, nullable=False),
    Column(
        "repo_id",
        UUID(as_uuid=True),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("status", JOB_STATUS, nullable=False),
    Column("failure_reason", Text, nullable=True),
    Column("stage", Text, nullable=True),
    Column("embed_done", Integer, nullable=True),
    Column("embed_total", Integer, nullable=True),
    _ts("requested_at", server_default=func.now(), nullable=False),
    _ts("started_at", nullable=True),
    _ts("finished_at", nullable=True),
    _ts("lease_expires_at", nullable=True),
    Column("attempts", Integer, nullable=False, server_default=text("0")),
    Column("cancel_requested", Boolean, nullable=False, server_default=text("false")),
    Column("commit_sha", Text, nullable=True),
    Column("summary", JSONB, nullable=True),
    Column("usage", JSONB, nullable=True),
    Index("ix_index_jobs_status_requested", "status", "requested_at"),
    Index("ix_index_jobs_owner_repo", "owner_id", "repo_id"),
    CheckConstraint("attempts >= 0", name="ck_index_jobs_attempts_nonneg"),
)


def _job_column(staging: bool) -> Column:
    """job_id on staging rows is a foreign key to index_jobs; on live rows it is a plain UUID."""
    args = [ForeignKey("index_jobs.id", ondelete="CASCADE")] if staging else []
    return Column("job_id", UUID(as_uuid=True), *args, nullable=False)


def _chunk_columns(staging: bool) -> list:
    """Shared columns for chunks and staging_chunks."""
    return [
        Column(
            "id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
        ),
        Column("owner_id", Text, nullable=False),
        Column(
            "repo_id",
            UUID(as_uuid=True),
            ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        Column("file_path", Text, nullable=False),
        Column("start_line", Integer, nullable=False),
        Column("end_line", Integer, nullable=False),
        Column("content", Text, nullable=False),
        Column("embedding", Vector(EMBEDDING_DIM), nullable=False),
        Column("commit_sha", Text, nullable=True),
        _ts("indexed_at", server_default=func.now(), nullable=False),
        _job_column(staging),
        CheckConstraint("start_line >= 1 AND end_line >= start_line", name="ck_chunks_lines"),
    ]


chunks = Table(
    "chunks",
    metadata,
    *_chunk_columns(staging=False),
    Index("ix_chunks_owner_repo", "owner_id", "repo_id"),
)

staging_chunks = Table(
    "staging_chunks",
    metadata,
    *_chunk_columns(staging=True),
    Index("ix_staging_chunks_owner_repo", "owner_id", "repo_id"),
    Index("ix_staging_chunks_job", "job_id"),
)


def _link_columns(staging: bool) -> list:
    """Shared columns for dependency_links and staging_dependency_links."""
    return [
        Column("id", BigInteger, primary_key=True, autoincrement=True),
        Column("owner_id", Text, nullable=False),
        Column(
            "repo_id",
            UUID(as_uuid=True),
            ForeignKey("repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        Column("from_path", Text, nullable=False),
        Column("to_path", Text, nullable=False),
        Column("kind", LINK_KIND, nullable=False),
        _job_column(staging),
    ]


dependency_links = Table(
    "dependency_links",
    metadata,
    *_link_columns(staging=False),
    UniqueConstraint("owner_id", "repo_id", "from_path", "to_path", "kind", name="uq_dep_links"),
    Index("ix_dependency_links_reverse", "owner_id", "repo_id", "to_path"),
)

staging_dependency_links = Table(
    "staging_dependency_links",
    metadata,
    *_link_columns(staging=True),
    Index("ix_staging_dep_links_job", "job_id"),
)

conversations = Table(
    "conversations",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("owner_id", Text, nullable=False),
    Column(
        "repo_id",
        UUID(as_uuid=True),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("title", Text, nullable=False),
    _ts("created_at", server_default=func.now(), nullable=False),
    _ts("updated_at", server_default=func.now(), nullable=False),
    Index("ix_conversations_owner_repo", "owner_id", "repo_id", "updated_at"),
)

conversation_turns = Table(
    "conversation_turns",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("owner_id", Text, nullable=False),
    Column(
        "conversation_id",
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("question", Text, nullable=False),
    Column("answer", Text, nullable=False),
    Column("citations", JSONB, nullable=False, server_default=text("'[]'::jsonb")),
    Column("confidence", Text, nullable=True),
    _ts("created_at", server_default=func.now(), nullable=False),
    Index("ix_conversation_turns_owner_conv", "owner_id", "conversation_id", "created_at"),
)

api_tokens = Table(
    "api_tokens",
    metadata,
    Column("id", UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")),
    Column("owner_id", Text, nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("label", Text, nullable=False),
    _ts("created_at", server_default=func.now(), nullable=False),
    _ts("last_used_at", nullable=True),
    _ts("revoked_at", nullable=True),
)

revoked_sessions = Table(
    "revoked_sessions",
    metadata,
    Column("owner_id", Text, primary_key=True),
    Column("jti", Text, primary_key=True),
    _ts("revoked_at", server_default=func.now(), nullable=False),
)

auth_codes = Table(
    "auth_codes",
    metadata,
    Column("code_hash", Text, primary_key=True),
    Column("owner_id", Text, nullable=False),
    _ts("expires_at", nullable=False),
)

# Tables that carry owner data and therefore get RLS (research R3, constitution I).
OWNER_SCOPED_TABLES = (
    "repositories",
    "chunks",
    "staging_chunks",
    "dependency_links",
    "staging_dependency_links",
    "index_jobs",
    "api_tokens",
)
