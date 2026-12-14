# Quickstart: Run RepoMind Locally

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Contract**: [rest-api.md](contracts/rest-api.md)

This guide runs RepoMind on a developer machine and checks the main behaviour by hand. It is a run-and-check guide, not an implementation guide. Implementation tasks belong in `tasks.md`.

---

## 1. Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 22 LTS
- A Supabase project (Postgres 16 with pgvector), plus a separate test database (see README)
- A GitHub App registered for sign-in only, with **no repository permissions**. Its callback URL is `http://localhost:8000/auth/github/callback` for local runs (PRD section 9).
- A Google AI Studio API key (`GOOGLE_API_KEY`), needed only for live runs. Automated tests do not use it.

## 2. Environment variables (names only)

Set these in a local `.env` at the repository root that is git-ignored. Backend commands read it only with `uv run --env-file ../.env` (from `backend/`). Exporting them in the shell also works. Never commit values. The full list, with groups, is in the README.

| Name | Used by |
|------|---------|
| `DATABASE_URL` | API and worker, role `repomind_app` |
| `DATABASE_OWNER_URL` | Migrations only |
| `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`, `GITHUB_OAUTH_REDIRECT_URL` | Sign-in |
| `SESSION_SIGNING_KEY` | Session tokens |
| `LOG_HASH_KEY` | Owner hashing in logs |
| `GOOGLE_API_KEY` | Generation, and embeddings with the default provider (live only) |
| `EMBEDDING_PROVIDER`, `OPENROUTER_API_KEY` | Embedding provider (`gemini` by default; `openrouter` needs its key) |
| `RETRIEVAL_MIN_SCORE`, `RETRIEVAL_HIGH_SCORE` | Confidence thresholds; set from evaluation |
| `FRONTEND_ORIGIN` | CORS (defaults to `http://localhost:5173`) |
| `VITE_API_BASE_URL` | Frontend dev server (`http://localhost:8000`) |

## 3. Local setup

1. Confirm `DATABASE_URL` and `DATABASE_OWNER_URL` point at your Supabase project. Migration 0001 enables pgvector.
2. Install backend dependencies: `uv sync --project backend`.
3. Run migrations as the owner role: `cd backend && uv run --env-file ../.env alembic upgrade head`. Migration 0007 turns row-level security off on `users` and `auth_codes`, which have no owner column.
4. Confirm the app role is not privileged. Connect as `repomind_app` and run `SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user;`. Both must be `false` (spike S2).
5. Install frontend dependencies: `npm ci --prefix frontend`.

## 4. Automated checks (no network, no paid calls)

Run these before any manual check. All must pass.

| Command | Proves |
|---------|--------|
| `cd backend && uv run ruff check app tests` | Lint (constitution, Workflow) |
| `cd backend && uv run pytest tests/unit` | Chunking, import resolution, secret and credential rules, limits, threshold rules, citation validation |
| `cd backend && uv run pytest tests/public_only` | Private and missing URLs both return `repo_not_public` with identical bodies; no clone call made (SC-006) |
| `cd backend && uv run pytest tests/isolation` | Owner isolation over every read function in `db/access.py`; RLS blocks cross-owner rows; deletion leaves no results (SC-005, SC-007, SC-027) |
| `cd backend && uv run pytest tests/api` | REST contract, auth on every route, CORS, fallback text, confidence, 5-repo limit, 20/min rate limit (SC-012, SC-015, SC-023) |
| `npm run --prefix frontend typecheck` | Strict TypeScript build (FR-038) |
| `cd backend && uv run python -m app.api.export_openapi > openapi.json && cd .. && npm run --prefix frontend gen:check` | Generated types match the OpenAPI schema (CI check) |
| `gitleaks detect --no-git --source .` | No secret-looking strings in the repository (optional; needs the gitleaks CLI installed) |

The whole backend suite needs the Postgres database from step 1 and the `TEST_OWNER_URL`, `TEST_DATABASE_URL`, and `TEST_APP_PASSWORD` variables. It refuses to start without them. See the README for the password caution. Tests use fakes for the model and GitHub clients.

## 5. Run the services locally

Two processes plus the frontend, each in its own terminal:

1. API: `cd backend && uv run --env-file ../.env uvicorn app.main:app --reload --port 8000`
2. Worker: `cd backend && uv run --env-file ../.env python -m app.jobs.worker`
3. Frontend: `VITE_API_BASE_URL=http://localhost:8000 npm run --prefix frontend dev`

Live indexing needs real GitHub and model access. The fakes in `backend/tests/fakes` are used only by the automated tests, so a manual run without credentials cannot index or answer.

## 6. Scenario walk-through

Each step names the spec item it checks. Use a session token from the web sign-in, or an API access token from `POST /tokens`, as `$TOKEN`.

**A. Refusal before anything is stored**
1. `POST /ingest` with a private repository URL and `authorization_confirmed: true`. Expect `404 repo_not_public` (US2-1).
2. `POST /ingest` with a missing repository URL. Expect the same body, byte for byte (US2-2).
3. `GET /repos`. Neither URL appears (SC-006).

**B. Confirmation required**
1. `POST /ingest` with a public URL and `authorization_confirmed: false`. Expect `400 authorization_required` and no job (US1-1).

**C. Accepted public indexing**
1. `POST /ingest` with a public URL and `authorization_confirmed: true`. Expect `202` with `job_id` (US1-2).
2. Poll `GET /jobs/{job_id}` until `done` or `failed`. Expect `done` with `summary.files_indexed` and a `skipped` list (FR-016).
3. Ask a question before it completes (`POST /ask`). Expect `409 repo_not_ready` and no answer (US1-5).

**D. Cited answers and fallback**
1. Ask five questions whose answers are in the repository. Each answer includes at least one citation with `file_path`, `start_line`, `end_line`, and `excerpt`, and `confidence` of `high` or `low` (US1-3, SC-003).
2. Ask about a topic the repository does not cover. Expect `answer` exactly `I don't have enough information in this repo.` and `confidence: null` (US1-4, SC-004).

**E. Secrets**
1. Index a fixture repository containing `.env` and a source file with a planted fake key.
2. The `.env` appears in `skipped` with `credential_filename`. The source file appears with `secret_detected`.
3. Search every response and the worker log for the fake key value. It must not appear (SC-009, FR-013).

**F. Limits**
- A repository above 2,000 indexable files fails the job with `repo_too_many_files` (SC-019).
- A file above 500 KB is listed as `file_too_large` while the rest indexes (SC-019).
- The sixth new repository for one user returns `409 repo_limit_reached`. Re-indexing an existing one is accepted (SC-012).
- The 21st question inside one minute returns `429 rate_limited` (SC-012).

**G. Failure leaves nothing visible**
1. Force a failure during the publish step of a re-index (test hook in the fake repository).
2. The job is `failed`. `POST /ask` still answers from the previous complete index, with unchanged results (FR-017, SC-013).

**H. Isolation and deletion**
1. User A indexes a repository. User B asks about it. Expect `404 repo_not_available` with no content (US3-1, SC-005).
2. User B's `GET /repos` does not list it (US3-2).
3. Both users index it. User A deletes theirs with `DELETE /repos/{id}` and gets `200`. User B's answers are unchanged (US3-3).
4. User A asks again. Expect `404 repo_not_available`, with no results (SC-007).

**I. Impact**
1. `POST /impact` on a known file in the test repository. Direct dependents are depth 1, indirect are depth 2 or more, and each entry shows its depth (US6-1, SC-010).
2. Impact on a file that is not indexed. Expect `404 file_not_in_index` (US6-2).
3. Impact on a `.md` file. Expect `dependency_info: "not_available"` and no dependents (US6-4).
4. Every impact response has `analysis_scope: "file_level"` and the scope note (US6-3).

**J. API access tokens**
1. Create a token with `POST /tokens`. The token value appears once, and `GET /tokens` never shows it (FR-043, SC-024).
2. Call `POST /ask` with the token as `$TOKEN`. Expect the same answer as the web app for the same question.
3. Revoke the token with `DELETE /tokens/{token_id}` and call again. Expect `401 unauthenticated`.

**K. Sign-in and session**
1. Sign in. Inspect the stored data: there is no GitHub user access token (SC-016, FR-003).
2. Call `POST /auth/logout`, then `GET /me` with the same session token. Expect `401` and the UI asks for sign-in again.

**L. Persistence across restarts**
1. Index a repository, stop the API and the worker, start them again, then ask a question. The answer is unchanged (SC-026).

## 7. Expected outcomes checklist

- [ ] Every automated check in section 4 passes.
- [ ] Scenarios A through L all behave as described.
- [ ] No response, log line, or stored record contains a planted secret value or repository content outside the owner's own answers.
- [ ] Latency and timing targets (SC-001, SC-002) and the citation evaluation (SC-003) are measured on benchmark repositories before the MVP is declared shipped (spec Assumptions, Dependencies).
