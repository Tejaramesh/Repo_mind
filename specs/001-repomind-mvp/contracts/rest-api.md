# REST API Contract: RepoMind MVP

**Feature**: [spec.md](../spec.md) · **Plan**: [plan.md](../plan.md) · **Data**: [data-model.md](../data-model.md)

This is the human-readable contract. The generated OpenAPI schema from FastAPI is the machine-readable source for `openapi-typescript`, and CI fails if the two diverge (constitution, Development Workflow).

Base path is `/` on the API origin. Bodies are JSON.

---

## Conventions

**Authentication.** Every data route requires `Authorization: Bearer <credential>`. The only routes without a credential are the three sign-in routes (`GET /auth/github/login`, `GET /auth/github/callback`, `POST /auth/exchange`), because they create the credential (constitution, CORS bullet). The credential is either a session token (from the web sign-in flow) or an API access token (`rmpat_…`) for API clients. Both resolve to one `owner_id`. Missing, invalid, expired, or revoked credentials return `401 unauthenticated`.

**Owner identity.** `owner_id` is never read from a request. Unknown body fields are ignored. Requests that name another user's identity are handled as the caller only (SC-015).

**Error shape.**

```json
{ "error": "<machine_code>", "message": "<human text>" }
```

Error messages never contain repository content, secret values, or stack traces.

**Rate limit.** `POST /ask` returns `429 rate_limited` with `Retry-After` when an owner exceeds 20 questions in 60 seconds.

**CORS.** Only the frontend origin set in `FRONTEND_ORIGIN` receives CORS headers. Other origins are refused by the browser; the server still enforces auth on every call (FR-040).

---

## Endpoints

### Sign-in

#### GET /auth/github/login
- Redirects to GitHub with a signed `state`. No repository scopes are requested (SC-022).

#### GET /auth/github/callback
- Validates `state`, exchanges the code, calls `GET /user`, discards the GitHub user token, creates or updates the user, creates a single-use login code, and redirects to the frontend with `?code=…`.
- On failure: redirects with `?error=signin_failed`.

#### POST /auth/exchange
Request: `{"code": "<login code>"}`
- `200` → `{"session_token": "…", "expires_at": "<iso8601>", "owner_login": "…"}`
- `400 invalid_code` for unknown, used, or expired codes.

#### GET /me
- `200` → `{"owner_login": "…"}`
- `401 unauthenticated` when the session is missing, invalid, or expired. The frontend then asks the user to sign in again (spec edge case).

#### POST /auth/logout
- Revokes the calling web session. `204` with no body. Other sessions and API access tokens are not affected.
- `401 unauthenticated` without a valid session.

### API access tokens

#### POST /tokens
Request: `{"label": "string (1–64 chars)"}`
- `201` → `{"id": "…", "label": "…", "token": "rmpat_…", "created_at": "…"}`
- `token` is returned **once**. No later response can reveal it (FR-043).

#### GET /tokens
- `200` → `[{"id", "label", "created_at", "last_used_at", "revoked_at"}]`. Never includes the token value or hash.

#### DELETE /tokens/{token_id}
- `200` → `{"revoked": true}`. `404` for unknown or foreign IDs.

### Indexing

#### POST /ingest
Request:
```json
{ "url": "https://github.com/owner/name", "authorization_confirmed": true }
```

Checks run in this order. The first failing check decides the response:

| Order | Check | Failure response |
|-------|-------|------------------|
| 1 | Authenticated | `401 unauthenticated` |
| 2 | `authorization_confirmed` is exactly `true` (FR-007) | `400 authorization_required` |
| 3 | URL is `https://github.com/{owner}/{name}` | `400 invalid_url` |
| 4 | Repository is public (no credentials; research R7) | `404 repo_not_public` (see below) |
| 5 | GitHub check was not rate-limited | `503 visibility_check_unavailable` |
| 6 | No job already active for this repo | `409 index_in_progress` |
| 7 | Owner has fewer than 5 repos, or this is a re-index (FR-015) | `409 repo_limit_reached` |

Success: `202 Accepted`
```json
{ "job_id": "uuid", "repo_id": "uuid", "status": "queued" }
```

**`repo_not_public`** (identical for private and missing repositories, FR-005):
```json
{ "error": "repo_not_public", "message": "This repository is not available. RepoMind only indexes public repositories." }
```
HTTP `404`. Nothing is cloned, indexed, or stored (SC-006). This body must be byte-identical for both cases; a test compares them.

#### GET /jobs/{job_id}
- `200`:
```json
{
  "job_id": "uuid",
  "repo_id": "uuid",
  "status": "queued | running | done | failed",
  "requested_at": "iso8601",
  "started_at": "iso8601 | null",
  "finished_at": "iso8601 | null",
  "failure_reason": "string | null",
  "summary": {
    "files_indexed": 0,
    "skipped": [ { "file_path": "src/config.py", "reason": "secret_detected" } ]
  }
}
```
- `summary` is present only when `status` is `done`. It is `null` otherwise.
- Skip reasons: `credential_filename`, `secret_detected`, `file_too_large`, `symlink`, `unreadable`.
- Failure reasons: `repo_too_many_files`, `repo_too_large`, `no_indexable_files`, `repo_deleted`, `interrupted`, `clone_failed`, `embedding_failed`.
- `404 job_not_found` for unknown or other owners' jobs.

### Repositories

#### GET /repos
- `200` → `[{ "repo_id", "source_url", "github_owner", "github_name", "has_complete_index", "index_status": "queued|running|done|failed|null", "indexed_at", "file_count", "commit_sha", "created_at" }]`
- Lists only the caller's repositories (FR-032).

#### DELETE /repos/{repo_id}
- `200` → `{"deleted": true, "repo_id": "uuid"}` after the transaction commits (FR-033).
- `404 repo_not_available` for unknown or foreign IDs (same code as the other routes).
- `500 deletion_failed` if the transaction rolls back. The message says deletion did not complete.
- The GitHub repository is never contacted (FR-034).
- Notice to users: "Indexed data persists until you delete it." (FR-036)

### Questions

#### POST /ask
Request: `{"repo_id": "uuid", "question": "string (1–1000 chars)"}`

Success with an answer: `200`
```json
{
  "answer": "string",
  "citations": [
    { "file_path": "app/auth.py", "start_line": 12, "end_line": 40, "excerpt": "short excerpt" }
  ],
  "confidence": "high | low"
}
```

Fallback (top score below the minimum threshold, or no valid citations, FR-023): `200`
```json
{
  "answer": "I don't have enough information in this repo.",
  "citations": [],
  "confidence": null
}
```
`answer` is exactly that string. The fallback is a normal response, not an error.

Errors:
- `404 repo_not_available`. The repo is not the caller's, or does not exist. The response does not say which (US3 scenario 1).
- `409 repo_not_ready` with `{"status": "queued|running|failed"}` when the repo has no complete index (research conflict 1).
- `429 rate_limited`.
- `503 answer_unavailable` after two malformed model responses. This is not the fallback.

### Impact

#### POST /impact
Request: `{"repo_id": "uuid", "file_path": "app/auth.py"}`

Success: `200`
```json
{
  "repo_id": "uuid",
  "file_path": "app/auth.py",
  "analysis_scope": "file_level",
  "scope_note": "This analysis is file-level. It does not assess individual functions or call graphs.",
  "dependency_info": "available",
  "dependents": [
    { "file_path": "app/routes.py", "depth": 1 },
    { "file_path": "app/main.py", "depth": 2 }
  ],
  "explanation": "string | null",
  "explanation_available": true
}
```

- `depth` is the shortest path length in the reverse import graph. Direct dependents are depth 1 (FR-028).
- For a file type without import analysis (not `.py`, `.js`, `.ts`): `dependency_info: "not_available"`, `dependents: null`, and a `message` field saying dependency information is not available for this file type (FR-031). It never reports zero dependents.
- If the explanation model call fails: `explanation: null`, `explanation_available: false`. Dependents are still returned.

Errors:
- `404 file_not_in_index` with the message "This file is not in the index." Nothing is guessed (FR-030).
- `404 repo_not_available` for unknown or foreign repositories.
- `429` is not applied to impact (the spec limits questions only).

---

## Status summary

| Route | Auth | Success | Notable errors |
|-------|------|---------|----------------|
| GET /auth/github/login | none | 302 | — |
| GET /auth/github/callback | none | 302 | `?error=signin_failed` |
| POST /auth/exchange | none (code) | 200 | 400 `invalid_code` |
| GET /me | session | 200 | 401 |
| POST /auth/logout | session | 204 | — |
| POST /tokens | session | 201 | 401 |
| GET /tokens | session | 200 | 401 |
| DELETE /tokens/{id} | session | 200 | 404 |
| POST /ingest | session or API token | 202 | 400, 404 `repo_not_public`, 409, 503 |
| GET /jobs/{id} | session or API token | 200 | 404 `job_not_found` |
| GET /repos | session or API token | 200 | 401 |
| DELETE /repos/{id} | session or API token | 200 | 404, 500 `deletion_failed` |
| POST /ask | session or API token | 200 | 404, 409, 429, 503 |
| POST /impact | session or API token | 200 | 404 `file_not_in_index`, 404 `repo_not_available` |
