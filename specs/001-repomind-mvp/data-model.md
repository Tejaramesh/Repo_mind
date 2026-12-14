# Data Model: RepoMind MVP (Public Repositories)

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Research**: [research.md](research.md)

Every table that holds user data carries `owner_id` and is protected by row-level security (research R3). The global `users` and `auth_codes` tables have no `owner_id`, so row-level security is off on them (migration 0007) and the app code controls access. Column types are logical; exact DDL is written in the first Alembic migration.

---

## Tables

### users
| Column | Type | Notes |
|--------|------|-------|
| `owner_id` | text, PK | GitHub numeric user ID. The only identity used for authorization. |
| `github_login` | text | Display only. Never used for authorization. |
| `created_at`, `last_seen_at` | timestamptz | |

No RLS: this table is read only during sign-in and only by the owner's own session.

### repositories
| Column | Type | Notes |
|--------|------|-------|
| `id` | uuid, PK | `repo_id` in the API |
| `owner_id` | text, FK users | RLS policy |
| `source_url` | text | Normalized `https://github.com/{owner}/{name}` |
| `github_owner`, `github_name` | text | Display casing kept |
| `repo_key` | text | Lowercased `{owner}/{name}`, used for uniqueness |
| `has_complete_index` | boolean, default false | Readiness for questions (FR-017) |
| `active_job_id` | uuid, null | The queued or running job, if any |
| `indexed_commit_sha` | text, null | Code version the live index reflects |
| `indexed_at` | timestamptz, null | |
| `file_count` | int, null | Indexed file count from the last successful publish |
| `created_at`, `updated_at` | timestamptz | |

Constraints: unique `(owner_id, repo_key)`. A repository row is created at submission, so a first-time index that fails leaves a row with `has_complete_index = false` until the user deletes it. The job failure reason tells the user what happened.

### index_jobs
| Column | Type | Notes |
|--------|------|-------|
| `id` | uuid, PK | `job_id` in the API |
| `owner_id` | text | RLS policy |
| `repo_id` | uuid, FK repositories, ON DELETE CASCADE | |
| `status` | enum: `queued`, `running`, `done`, `failed` | The four states in FR-008 |
| `failure_reason` | text, null | Machine code from research R9. Never contains repository content. |
| `requested_at`, `started_at`, `finished_at` | timestamptz | |
| `lease_expires_at` | timestamptz, null | Set while running; renewed every 30 s |
| `attempts` | int, default 0 | Requeue limit is 2 |
| `cancel_requested` | boolean, default false | Set by deletion (research conflict 7) |
| `commit_sha` | text, null | |
| `summary` | jsonb, null | `{files_indexed, skipped: [{file_path, reason}]}` |
| `usage` | jsonb, null | `{embedding_tokens, embedding_requests, duration_ms}` (FR-045) |

Indexes: `(status, requested_at)` for the claim query; `(owner_id, repo_id)`.

### staging_chunks
Same columns as `chunks`, plus `job_id` (FK index_jobs, ON DELETE CASCADE). Written only by the worker and removed at publish or failure. RLS policy applies.

### chunks (live passages)
| Column | Type | Notes |
|--------|------|-------|
| `id` | uuid, PK | Used as the citation key internally |
| `owner_id` | text | RLS policy |
| `repo_id` | uuid, FK repositories, ON DELETE CASCADE | |
| `file_path` | text | Repository-relative, forward slashes |
| `start_line`, `end_line` | int | 1-based, inclusive |
| `content` | text | Repository content. Never logged. |
| `embedding` | vector(1024) | `voyage-code-3` |
| `commit_sha` | text | |
| `indexed_at` | timestamptz | |
| `job_id` | uuid | Job that published the row |

Indexes: `(owner_id, repo_id)` (btree). No vector index in MVP (research R4).

### staging_dependency_links
Same columns as `dependency_links`, plus `job_id`. RLS policy applies.

### dependency_links (live import graph)
| Column | Type | Notes |
|--------|------|-------|
| `id` | bigserial, PK | |
| `owner_id` | text | RLS policy |
| `repo_id` | uuid, FK repositories, ON DELETE CASCADE | |
| `from_path` | text | The importing file |
| `to_path` | text | The imported file (inside the repository) |
| `kind` | enum: `static`, `dynamic`, `alias` | |
| `job_id` | uuid | |

Constraints: unique `(owner_id, repo_id, from_path, to_path, kind)`. Indexes: `(owner_id, repo_id, to_path)` for reverse lookups.

### api_tokens
| Column | Type | Notes |
|--------|------|-------|
| `id` | uuid, PK | |
| `owner_id` | text | RLS policy |
| `token_hash` | text, unique | SHA-256 of the full `rmpat_…` value. The value itself is never stored. |
| `label` | text | User-supplied name |
| `created_at`, `last_used_at`, `revoked_at` | timestamptz, null | |

Constraint: lookup by `token_hash` happens before any RLS context exists. The token lookup function is `SECURITY DEFINER` and returns only `owner_id` and `revoked_at` for a matching hash (research R18).

### auth_codes
| Column | Type | Notes |
|--------|------|-------|
| `code_hash` | text, PK | SHA-256 of the one-time code |
| `owner_id` | text | |
| `expires_at` | timestamptz | 60 seconds after creation |

Rows are deleted on exchange and by a periodic sweep. No RLS: looked up by hash before a session exists.

### Not stored
- GitHub user access tokens (research R17, FR-003).
- Session tokens. These are signed and verified without storage.
- Question logs. Questions produce structured log events only (FR-044), not database rows.
- Skipped files' content. Only path and reason are kept, in `index_jobs.summary`.

---

## Access rules

All reads and writes against `repositories`, `chunks`, `staging_*`, `dependency_links`, `index_jobs`, and `api_tokens` go through one module, `app/db/access.py`. Each function takes `owner_id` and, where relevant, `repo_id` and adds both to its SQL. Call sites never build these predicates.

Functions the access layer exposes:

| Function | Scope | Used by |
|----------|-------|---------|
| `list_repositories(owner)` | owner | `GET /repos` |
| `get_repository(owner, repo_id)` | owner, repo | ask, impact, delete, re-index check |
| `find_repository_by_key(owner, repo_key)` | owner | ingest |
| `count_repositories(owner)` | owner | 5-repo limit (FR-015) |
| `create_or_reset_job(owner, repo_id, …)` | owner, repo | ingest |
| `get_job(owner, job_id)` | owner, job | `GET /jobs/{job_id}`; unknown or foreign IDs return 404 |
| `search_chunks(owner, repo_id, vector, k=8)` | owner, repo | ask |
| `file_is_indexed(owner, repo_id, file_path)` | owner, repo | impact 404 |
| `reverse_links(owner, repo_id)` | owner, repo | impact BFS |
| `write_staging_chunks(owner, repo_id, job_id, rows)` | owner, repo, job | worker |
| `write_staging_links(owner, repo_id, job_id, rows)` | owner, repo, job | worker |
| `publish_job(owner, repo_id, job_id, …)` | owner, repo, job | worker (transaction below) |
| `delete_repository(owner, repo_id)` | owner, repo | `DELETE /repos/{id}` |
| `token_by_hash(hash)` | none, via `SECURITY DEFINER` | auth only |

The isolation test suite calls every function above with a second owner's identity and asserts zero rows (SC-027).

---

## Repository and job states

```text
Repository
  has_complete_index: false ──publish──▶ true
  has_complete_index: true  ──re-index submitted──▶ true (old index answers)
                             ──publish──▶ true (new index replaces old)

Job
  queued ──claim──▶ running ──publish ok──▶ done
                       │
                       ├──error──────────────────────▶ failed (reason)
                       ├──lease expired, attempts<2──▶ queued
                       ├──lease expired, attempts=2──▶ failed (interrupted)
                       └──cancel_requested at publish─▶ failed (repo_deleted)
```

Readiness for `POST /ask` is `repository.has_complete_index`, not the job status (research conflict 1 and 3).

---

## Publish transaction (research R5)

Single transaction, run by the worker under `app.owner_id` set to the job owner:

1. `SELECT ... FROM repositories WHERE id = :repo FOR UPDATE`. If the row is gone, or the job's `cancel_requested` is true, abort.
2. `DELETE FROM chunks WHERE owner_id = :o AND repo_id = :r`
3. `DELETE FROM dependency_links WHERE owner_id = :o AND repo_id = :r`
4. `INSERT INTO chunks SELECT … FROM staging_chunks WHERE job_id = :j`
5. `INSERT INTO dependency_links SELECT … FROM staging_dependency_links WHERE job_id = :j`
6. `UPDATE repositories SET has_complete_index = true, indexed_commit_sha, indexed_at, file_count, active_job_id = NULL`
7. `UPDATE index_jobs SET status = 'done', finished_at, summary, usage, lease_expires_at = NULL`
8. `DELETE FROM staging_chunks WHERE job_id = :j` and the same for `staging_dependency_links`
9. Commit.

If any step fails, the transaction rolls back. A separate cleanup then deletes staging rows for the job and sets the job to `failed` with a reason. The previous live rows are untouched throughout, because the delete in step 2 is not visible to other sessions until commit.

Deletion (`delete_repository`) is also one transaction. Deleting `repositories` cascades to `chunks`, `dependency_links`, `index_jobs`, and the staging tables, which satisfies FR-033 and FR-026. Before deleting, it sets `cancel_requested` on any active job so the worker's publish step fails cleanly. Any error rolls back everything, and the API reports `deletion_failed` (FR-033: the user is told deletion did not complete).

---

## Validation rules

- `owner_id` is set from the verified session or API access token only. Body fields named `owner_id` are ignored and never read (SC-015).
- `repo_key` is lowercased and derived from the parsed URL. Only `https://github.com/{owner}/{name}` is accepted. A trailing `.git` is stripped.
- `file_path` values are normalized, have no leading `/` and no `..` segments, and are compared exactly as stored.
- `start_line >= 1`, `end_line >= start_line`.
- `embedding` has exactly 1,024 dimensions. A mismatch fails the job before publish.
- `confidence`, when present, is `high` or `low`. It is computed by the server, not taken from the model (research R15).
