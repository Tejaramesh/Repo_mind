# Quickstart: RepoMind MVP Validation Guide

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Contracts**: [rest-api.md](contracts/rest-api.md), [mcp-tools.md](contracts/mcp-tools.md)

This guide proves the feature works end to end. It is a run-and-check guide, not an implementation guide. Implementation tasks belong in `tasks.md`.

---

## 1. Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 22 LTS
- Docker (for local Postgres with pgvector and for CI parity)
- A GitHub App registered for sign-in only, with **no repository permissions** and a callback URL pointing at the backend (PRD section 9, developer setup)
- Google AI Studio and Voyage API keys, needed only for live runs. Automated tests do not use them.

## 2. Environment variables (names only)

Set these in a local `.env` that is git-ignored, or in the shell. Never commit values.

| Name | Used by |
|------|---------|
| `DATABASE_URL` | API and worker, role `repomind_app` |
| `DATABASE_OWNER_URL` | Migrations only |
| `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET` | Sign-in |
| `SESSION_SIGNING_KEY` | Session tokens |
| `LOG_HASH_KEY` | Owner hashing in logs |
| `GOOGLE_AI_STUDIO_API_KEY` | Generation (live only) |
| `VOYAGE_API_KEY` | Embeddings (live only) |
| `RETRIEVAL_MIN_SCORE`, `RETRIEVAL_HIGH_SCORE` | Confidence thresholds; set from evaluation |
| `FRONTEND_ORIGIN`, `FRONTEND_PREVIEW_PROJECT` | CORS |
| `VITE_API_BASE_URL` | Frontend build |
| `REPOMIND_API_BASE_URL`, `REPOMIND_API_TOKEN` | MCP adapter |

## 3. Local setup

1. Start Postgres with pgvector (`docker compose up -d db`, service defined in the repository root compose file).
2. Install backend dependencies: `uv sync --project backend`.
3. Run migrations as the owner role: `uv run --project backend alembic upgrade head`.
4. Confirm the app role is not privileged. Connect as `repomind_app` and run `SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user;`. Both must be `false` (spike S2).
5. Install frontend dependencies: `npm ci --prefix frontend`.

## 4. Automated checks (no network, no paid calls)

Run these before any live check. All must pass.

| Command | Proves |
|---------|--------|
| `uv run --project backend ruff check backend` | Lint (constitution, Workflow) |
| `uv run --project backend pytest backend/tests/unit` | Chunking, import resolution, secret and credential rules, limits, threshold rules, citation validation |
| `uv run --project backend pytest backend/tests/public_only` | Private and missing URLs both return `repo_not_public` with identical bodies; no clone call made (SC-006) |
| `uv run --project backend pytest backend/tests/isolation` | Owner isolation over every read function in `db/access.py`; RLS blocks cross-owner rows; deletion leaves no results (SC-005, SC-007, SC-027) |
| `uv run --project backend pytest backend/tests/api` | REST contract, auth on every route, CORS, fallback text, confidence, 5-repo limit, 20/min rate limit (SC-012, SC-015, SC-023) |
| `npm run --prefix frontend typecheck` | Strict TypeScript build (FR-38) |
| `uv run --project backend python -m app.api.export_openapi \| npm run --prefix frontend gen:check` | Generated types match the OpenAPI schema (CI check) |
| `gitleaks detect --no-git --source .` | No secret-looking strings in the repository |

Isolation and deletion tests need the Postgres service from step 3. Other tests use fakes for Voyage, Gemma, and GitHub.

## 5. Run the services locally

Two processes plus the frontend:

1. API: `uv run --project backend uvicorn app.main:app --reload --port 8000`
2. Worker: `uv run --project backend python -m app.jobs.worker`
3. Frontend: `VITE_API_BASE_URL=http://localhost:8000 npm run --prefix frontend dev`

Live indexing needs real GitHub, Voyage, and Gemma access. Without them, use the fakes in `backend/tests/fakes` through the API test harness.

## 6. Scenario walk-through

Each step names the spec item it checks. Use a session token from the web sign-in, or a PAT from `POST /tokens`, as `$TOKEN`.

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

**J. Agent tools**
1. Create a PAT with `POST /tokens`. Note that the token value appears once and `GET /tokens` never shows it (FR-043, SC-024).
2. Configure the MCP adapter with `REPOMIND_API_TOKEN` and call `ask_repo` and `analyze_impact` on an indexed public repository. Results match the web app for the same inputs (US7-1, SC-011).
3. Revoke the token and call again. The call is refused (US7-2).

**K. Sign-in and session**
1. Sign in. Inspect the stored data: there is no GitHub user access token (SC-016, FR-003).
2. Let the session expire, or use an expired token. `GET /me` returns `401` and the UI asks for sign-in again.

**L. Persistence**
1. Index a repository, redeploy the API and worker, then ask a question. The answer is unchanged (SC-026).

## 7. Live benchmark checks (on `main` only)

These use CI secrets and real services. They are not part of the per-commit gate.

- **Timing (SC-001)**: index a benchmark repository of about 100 files and one of about 500 files. Record time from submission to `done`. Targets are under 30 seconds and under 2 minutes.
- **Latency (SC-002)**: time 20 questions on an indexed benchmark repository. The 95th percentile should be under 8 seconds, excluding the first request after inactivity.
- **Citation evaluation (SC-003)**: run `backend/evals/run_eval.py` on at least 30 questions per benchmark repository. At least 80% must cite a supporting file.
- **Model pin (SC-028)**: the `gemma-4-26b-a4b-it` test passes on `main`.
- **Usage (SC-025, FR-045)**: each indexing job records embedding tokens and duration.

## 8. Expected outcomes checklist

- [ ] Every automated check in section 4 passes.
- [ ] Scenarios A through L all behave as described.
- [ ] No response, log line, or stored record contains a planted secret value or repository content outside the owner's own answers.
- [ ] Live benchmark checks in section 7 are recorded before the MVP is declared shipped (spec Assumptions, Dependencies).
