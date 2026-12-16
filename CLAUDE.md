# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Setup and the environment variable list are in README.md (Local setup, Environment variables). They are not repeated here.

**Backend** (Python 3.12, uv; run from `backend/`):
- Lint: `uv run ruff check app tests`. Format check: `uv run ruff format --check app tests`. The format check currently flags 2 files.
- All tests: `uv run pytest`. One file: `uv run pytest tests/api/test_ask.py`. One test: `uv run pytest tests/api/test_ask.py::test_name`.
- **Every test needs Postgres**, including unit tests. The autouse session fixture in `tests/conftest.py` runs migrations. Export `TEST_OWNER_URL`, `TEST_DATABASE_URL`, and `TEST_APP_PASSWORD`, pointing at a separate test database, never the Supabase database in `DATABASE_URL`. The suite refuses to start without them. Each test truncates the owner tables first.
- Migrations (owner role): `uv run --env-file ../.env alembic upgrade head`.
- API and worker are separate processes, and both must run locally:
  - `uv run --env-file ../.env uvicorn app.main:app --reload --port 8000`
  - `uv run --env-file ../.env python -m app.jobs.worker`

**Frontend** (React, Vite, Vitest; run from the root with `--prefix frontend`, or from `frontend/`):
- `npm run --prefix frontend typecheck`, `... test`, `... build`, `... dev`
- One test file: `npm run --prefix frontend test -- src/indexing.test.ts`

**API types:** after any route or schema change, regenerate the schema and then the TypeScript types:
`cd backend && uv run python -m app.api.export_openapi > openapi.json`, then `npm run --prefix frontend gen`.
Do not hand-edit `frontend/src/api/schema.gen.ts`. It must match the regenerated `openapi.json`.

**Pre-commit** (`.pre-commit-config.yaml`) runs the ruff and pytest commands above. It applies only where `pre-commit install` has been run.

There is no CI. The GitHub Actions workflow was removed.

## Architecture

The API and the worker are separate processes. They share only the database, a Supabase Postgres project (`DATABASE_URL`, `DATABASE_OWNER_URL`). The API enqueues `index_jobs` rows, and the worker claims them.

- **API** (`app/main.py`): `create_app(settings, providers)` builds the app. Routers are in `app/api/routes/`, and business logic is in `app/services/`. Tests call `create_app` with fake providers.
- **Worker** (`app/jobs/worker.py`): loops on `queue.claim()`, which calls the SQL function `claim_next_job()`. The claim also reaps expired leases. The worker renews its lease every 30s (`LEASE_SECONDS=120`), retries a job up to `MAX_JOB_ATTEMPTS=2`, and sleeps when idle.

### Owner isolation (the central rule; constitution Principle I)

- **Identity comes only from the `Authorization` header** (`app/api/deps.py`). It is either a session token (signed with `SESSION_SIGNING_KEY`, and checked against `revoked_sessions` on every request) or a personal access token (`rmpat_…`, stored as a hash). Request bodies and query strings never supply `owner_id`.
- **`app/db/access.py` is the only module that touches owner-scoped tables.** Each function adds the `owner_id` and `repo_id` predicates itself, and runs in `owner_transaction()`, which sets `app.owner_id` for row-level security. Postgres RLS is the second layer. The app connects as the non-owner role `repomind_app`.
- `tests/unit/test_no_direct_sql.py` fails if any other module names those tables in SQL or in attribute access. Services and routes also may not import `app.db.models` or `app.db.session`.
- The constitution names `claim_job()` and `token_by_hash()` as the only cross-owner exceptions. Both use `system_transaction()`. `consume_auth_code()` and `purge_expired_auth_codes()` also use `system_transaction()`, because `auth_codes` has no RLS and holds no repository data.
- Saved conversations are owner-scoped (`conversations` and `conversation_turns`, migration 0008). They are reached only through `access.py` functions (`save_turn`, `list_conversations`, `get_conversation`, `delete_conversation`, `conversation_exists`), and deleting a repository cascades to them.

### Ingestion (`app/ingestion/pipeline.py: run_job`)

- The job moves through the stages clone → discover → scan → links → chunk → embed → publish. Each stage is recorded with `access.set_job_stage`.
- The clone is shallow, goes to a temp directory, and is removed on every path (`clone_to_tempdir`). `discovery.py` applies the skip rules. `secrets.scan_text` (detect-secrets) excludes any file that contains a secret.
- Chunking is dispatched by extension in `ingestion/chunking/__init__.py`. `.py` uses `ast`, `.js`/`.ts` use tree-sitter, and everything else uses 1,500-character windows.
- Import edges are built per language in `ingestion/imports/`. Files with no import parser use basename reference matching.
- **Atomic publish:** chunks and edges go to `staging_*` tables first. `access.publish_job` then makes them live in one transaction. Until that commits, the repository is not queryable.
- On failure, `cleanup_failed_job` records a fixed reason code. Exception text is never stored or logged (FR-013). Do not add `str(exc)` to logs or to the database.

### Question answering (`services/qa_service.py` → `retrieval/`)

- `retrieval/search.retrieve` embeds the question, then runs `access.search_chunks` (vector) and `access.keyword_chunks` (keyword) for `TOP_K=8` each. It merges the two lists by reciprocal rank and keeps the top `TOP_K`. A chunk keeps its vector score (0.0 for keyword-only hits).
- `POST /ask/stream` (`services/qa_service.ask_stream`) streams the same question as server-sent events. Retrieval and the gate run first, then `sources` is sent. The model writes plain text with inline `[n]` citations (`retrieval/stream_answer.py`, its own prompt). Its text streams as `text` events, and `done` carries the checked answer. Tool rounds stream `status` events. A tool round or an empty reply sends `reset`. The JSON route below is unchanged.
- `retrieval/answer.answer_question`:
  - If the best vector score is below `RETRIEVAL_MIN_SCORE`, it returns the fixed fallback without calling the model.
  - Otherwise the model returns JSON citing `chunk_index` values. The retrieved passages sit between `<<<DATA>>>` delimiters. The server maps the indices to file and line ranges, drops invalid or duplicate ones, and returns the fallback if none remain.
  - Confidence (`high` or `low`) is computed from the best vector score against `RETRIEVAL_HIGH_SCORE`, never taken from the model.
  - Two malformed model replies in a row raise `AnswerUnavailable` (HTTP 503). They do not produce the fallback.
  - The model may call read-only tools (`agent/tools.py`: `search_code`, `read_file`, `get_repo_overview`, `list_dependents`) through the bounded loop in `agent/loop.py` (max 2 tool rounds, 4 calls per round, and a 45-second budget after which tools are withheld). Each tool reads through `access.py` with the owner and repo fixed by the server. Tool results are passed as `<<<DATA>>>` data, and citations may refer to any chunk the model saw.

### Impact analysis (`services/impact_service.py`, `impact/graph.py`, `impact/explain.py`)

A breadth-first walk over the reverse import edges. Results are file-level only, and each dependent carries its depth. `impact/explain.py` then asks the generation model for a plain-language explanation through the same bounded tool loop. If that fails, the dependents are still returned, with `explanation_unavailable_reason` set.

### Providers (`app/providers.py`, `app/main.py: Providers`)

- `Providers` is the dependency-injection container. `build_production_providers()` reads the environment. If `OPENROUTER_API_KEY` is missing, `app/main.py` logs a warning and starts with empty providers, so ingest and ask cannot run.
- Both model roles use OpenRouter with `OPENROUTER_API_KEY`:
  - **Embeddings (indexing and question embedding):** `openai/text-embedding-3-small` at 1,024 dimensions (`app/llm/openrouter_embeddings.py`). `EMBEDDING_PROVIDER` defaults to `openrouter`, which is the only value in use. Questions are embedded with the same model as the index, so the two must match. Changing the model requires re-indexing every repository.
  - **Generation (ask answers and impact explanations):** `anthropic/claude-haiku-5.5` (`app/llm/openrouter_generation.py`, pinned as `GENERATION_MODEL` in `app/config.py`).
- Tests inject fakes from `tests/fakes/` through the `providers` fixture, so they make no network calls.

### Frontend (`frontend/src/`)

- All backend calls go through `src/api/client.ts`. Components never call `fetch` directly.
- The session token lives in `sessionStorage`. Any 401 returns the user to sign-in through `setUnauthorizedHandler`.
- The main UI is a command console. `commands/parse.ts` parses `/ask`, `/impact`, and `/help` and enforces the length limits before a request is sent. Saved conversations are listed by `components/ConversationHistory.tsx`, which the console uses.
- `vite.config.ts` sets `envDir: ".."`, so `VITE_*` values come from the root `.env`.

### Specs and scope

- Each feature needs a spec, plan, and tasks under `specs/<feature>/` before implementation starts. The constitution is in `.specify/memory/constitution.md`, and the `speckit-*` skills in `.claude/skills/` drive that workflow.
- Product scope is in `docs/PRD.md`.

## Known conflicts

- `.specify/memory/constitution.md` is version 4.0.0, which is pending owner approval. Its generation text still mentions a Gemma fallback, and no Gemma code path is wired in production (`Providers.fallback` is never set). Resolve this when the amendment is approved.
