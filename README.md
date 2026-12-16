# RepoMind

RepoMind answers cited questions about a public GitHub repository and shows file-level impact analysis.
You sign in with GitHub, index a public repository, then ask questions about it or check which files depend on a file you pick.

- Only public repositories are accepted.
- Indexed repository content and its embeddings are stored until you delete them with the delete action. Your saved questions and answers (conversations) are stored the same way, until you delete them. Deleting a repository also deletes its conversations. Deleting removes RepoMind's stored data only. The GitHub repository is not changed.
- RepoMind only reads repository content. It never edits files or writes to GitHub.

## How it works

1. **Ingest.** The API checks that the repository is public, using an unauthenticated GitHub request, before any row is written. A private and a missing repository get the same refusal. The worker then shallow-clones the repository into a temporary directory, walks the files, and skips files it must not read (such as `.env`, `*.pem`, `id_rsa*`, `credentials.json`, and `*.key`). Every other eligible file is scanned for secrets, and a file with a detected secret is excluded. The clone is deleted when the job ends, including on failure.
2. **Chunk.** Python files are split by their syntax tree (`ast`). JavaScript and TypeScript files are split with tree-sitter. Other text files are split into windows of up to 1,500 characters with a 150-character overlap.
3. **Embed.** Each chunk is embedded through OpenRouter and stored in Postgres with pgvector. Import statements in Python, JavaScript, TypeScript, HTML/CSS, and Java files are recorded as a file-level import graph. Other files are linked to the files that name them.
4. **Publish.** Chunks, embeddings, and graph rows are written to staging tables and published in one transaction. A failed job leaves the previous complete index in place. A repository is not ready for questions until its first index is published.
5. **Retrieve.** A question is embedded and searched against the caller's own repository with both vector search and keyword search. The two result lists are merged, and the top 8 chunks are kept.
6. **Answer with citations.** The generation model answers from the retrieved chunks and cites them by number. It can also call read-only tools (search code, read a file, get the repository overview, list dependents) for up to 2 rounds before it answers. The server maps each citation to a file path and line range, and drops citations that do not match a chunk the model saw. If the best vector score is below `RETRIEVAL_MIN_SCORE`, or no valid citation remains, the answer is exactly `I don't have enough information in this repo.` Otherwise the answer carries `high` or `low` confidence, based on `RETRIEVAL_HIGH_SCORE`.
7. **Impact analysis.** For a file in the index, a breadth-first walk over the reverse import graph lists the files that depend on it, each with its depth. Direct dependents are depth 1. The model then writes a plain-language explanation drawing on up to 20 of those dependents. If the model cannot answer, the dependents are still returned with a reason code. Every result states that the analysis is file-level and does not assess functions or call graphs.

Every read and write is limited to the signed-in owner's data. The access functions add the owner filter, and Postgres row-level security is a second layer. The app connects as a non-owner role.

## Tech stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, SQLAlchemy 2 (Core) with psycopg, Alembic, httpx, PostgreSQL 16 with pgvector (Supabase), uv.
- **Ingestion:** GitPython, detect-secrets, Python `ast`, tree-sitter (JavaScript and TypeScript).
- **Models (OpenRouter only):** generation with `anthropic/claude-haiku-5.5` (tool calling). Embeddings with `openai/text-embedding-3-small` at 1,024 dimensions. Changing the embedding model requires re-indexing every repository.
- **Frontend:** React 18, TypeScript (strict), Vite, Tailwind CSS, react-markdown with remark-gfm and rehype-highlight, openapi-typescript for generated API types, Vitest with jsdom and Testing Library for tests.

The generation model ID is pinned in `backend/app/config.py`. A test fails if the configured model differs from `anthropic/claude-haiku-5.5`.

## Local setup

**Prerequisites:** Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22 LTS, and a Supabase project (Postgres 16 with pgvector).

1. **Register a GitHub App for sign-in only.** Grant it **no repository permissions**. Set its callback URL to the API's `/auth/github/callback` route (for local runs, `http://localhost:8000/auth/github/callback`). The sign-in flow requests no scope, and RepoMind does not keep the GitHub user token.
2. **Set the environment variables.** Put the values in a git-ignored `.env` file at the repository root. The backend reads that file only when it is passed with `--env-file ../.env`, so every backend command below includes that flag. Exporting the variables in your shell also works. The names are listed below. Never commit values.
3. **Set up the database.** RepoMind uses a Supabase Postgres project. Put its connection strings in `DATABASE_URL` (role `repomind_app`) and `DATABASE_OWNER_URL` (owner role). Migration 0001 enables the `vector` extension, which Supabase provides.
4. **Install the backend.** `uv sync --project backend`
5. **Run migrations as the owner role.** `cd backend && uv run --env-file ../.env alembic upgrade head`. Migration 0007 turns row-level security off on the `users` and `auth_codes` tables. They have no `owner_id` column. With RLS on and no policy, the app role could not insert into them, and sign-in failed.
6. **Install the frontend.** `npm ci --prefix frontend`
7. **Run the API** (terminal 1): `cd backend && uv run --env-file ../.env uvicorn app.main:app --reload --port 8000`
8. **Run the indexing worker** (terminal 2): `cd backend && uv run --env-file ../.env python -m app.jobs.worker`
9. **Run the frontend** (terminal 3): `VITE_API_BASE_URL=http://localhost:8000 npm run --prefix frontend dev`, then open `http://localhost:5173`.

The API and the worker are separate processes. Start both, or indexing jobs stay queued.

## Environment variables

Names only. Set values in your local environment. Never commit them.

**Database**
- `DATABASE_URL`: API and worker, role `repomind_app`.
- `DATABASE_OWNER_URL`: migrations only, owner role.

**GitHub sign-in**
- `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`
- `GITHUB_OAUTH_REDIRECT_URL`: the callback URL registered on the GitHub App.

**Sessions and logs**
- `SESSION_SIGNING_KEY`: signs session tokens.
- `LOG_HASH_KEY`: keys the HMAC that hashes owner IDs in logs.

**Models**
- `OPENROUTER_API_KEY`: generation and embeddings. The OpenRouter workspace guardrail must allow `anthropic/claude-haiku-5.5` and `openai/text-embedding-3-small`.
- `EMBEDDING_PROVIDER`: leave unset or set to `openrouter`, the only embedding provider in use.

**Retrieval thresholds**
- `RETRIEVAL_MIN_SCORE`, `RETRIEVAL_HIGH_SCORE`: set from the evaluation set. Required when `APP_ENV` is `production`. The minimum must not exceed the high value.

**Web and app**
- `FRONTEND_ORIGIN`: the one browser origin allowed by CORS. Defaults to `http://localhost:5173`.
- `FRONTEND_PREVIEW_PROJECT`: optional. The Vercel project name whose preview deployments (`https://<project>-*.vercel.app`) CORS also allows.
- `APP_ENV`: `development` by default.
- `VITE_API_BASE_URL`: frontend build setting, the API base URL.

**Tests only**
- `TEST_OWNER_URL`: owner role for migrations and fixtures.
- `TEST_DATABASE_URL`: application role `repomind_app` on the same test database.
- `TEST_APP_PASSWORD`: password set for `repomind_app` at the start of a test run.

## Tests and lint

    cd backend && uv run ruff check app tests && uv run ruff format --check app tests
    cd backend && uv run pytest
    npm run --prefix frontend typecheck
    npm run --prefix frontend test

The backend test suite refuses to start unless `TEST_OWNER_URL`, `TEST_DATABASE_URL`, and `TEST_APP_PASSWORD` are set. Export them in your shell. Do not put them in `.env`. They must point at a separate Postgres 16 database with pgvector, never the database in `DATABASE_URL`. For example, use a second Supabase project or a local Postgres: `postgresql+psycopg://postgres:<password>@localhost:5432/repomind_test`.

**Caution:** The test harness truncates the owner tables before every test, and at the start of each run it sets the password of `repomind_app` to `TEST_APP_PASSWORD`. Postgres roles are shared across a whole cluster. A test database on the same cluster as your app database would erase its data and break its sign-in. Keep the test database in a separate project or cluster.

The tests use fake model and GitHub clients, so they make no network or paid calls.

To regenerate the frontend API types after an API change:

    cd backend && uv run python -m app.api.export_openapi > openapi.json
    npm run --prefix frontend gen

The first command writes `backend/openapi.json`, which the second reads. Re-run both after any API change so the committed types match the schema.

## API overview

The REST API serves the web app and any API client. Every data route needs `Authorization: Bearer <token>`. The token is either a session token from the web sign-in or an API access token (`rmpat_…`) created with `POST /tokens`.

- **Sign-in:** `GET /auth/github/login`, `GET /auth/github/callback`, `POST /auth/exchange`, `POST /auth/logout`, `GET /me`
- **API access tokens:** `POST /tokens`, `GET /tokens`, `DELETE /tokens/{token_id}`
- **Indexing:** `POST /ingest`, `GET /jobs/{job_id}`
- **Repositories:** `GET /repos`, `DELETE /repos/{repo_id}`
- **Questions and impact:** `POST /ask`, `POST /ask/stream`, `POST /impact`. `POST /ask` saves each answer to a conversation, and takes an optional `conversation_id` to continue one. `POST /ask/stream` takes the same body and streams server-sent events (`sources`, `status`, `text`, `reset`, `done`, `error`) so the answer appears as it is written. The web console uses it.
- **Saved conversations:** `GET /repos/{repo_id}/conversations`, `GET /conversations/{conversation_id}`, `DELETE /conversations/{conversation_id}`

Full request and response shapes, error codes, and status codes are in [specs/001-repomind-mvp/contracts/rest-api.md](specs/001-repomind-mvp/contracts/rest-api.md).
