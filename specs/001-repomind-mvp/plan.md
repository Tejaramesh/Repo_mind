# Implementation Plan: RepoMind MVP (Public Repositories)

**Branch**: `001-repomind-mvp` (spec directory name; the repository is checked out on `main` and no feature branch was created) | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-repomind-mvp/spec.md`

**Also governed by**: [docs/PRD.md](../../docs/PRD.md) v1.0.0 (stack and limits) and [constitution](../../.specify/memory/constitution.md) v2.0.1 (principles win on conflict).

## Summary

RepoMind lets a signed-in user index a public GitHub repository, then ask cited questions about it or run a file-level impact analysis. All data is owner-scoped.

The approach:

- **Ingestion** runs in a separate worker process that claims jobs from a Postgres table. It checks visibility without credentials, shallow-clones into a temporary directory, walks and filters files, scans for secrets, chunks code, embeds it with `voyage-code-3`, builds a file-level import graph, and writes to staging tables. One transaction publishes the result and marks the repository ready. A failed job leaves the previous complete index untouched.
- **Questions** retrieve the top 8 chunks filtered by owner and repository. The server computes confidence from the top score, and Gemma (`gemma-4-26b-a4b-it`) writes an answer whose citations are checked against the retrieved chunks.
- **Impact analysis** is a breadth-first walk over the stored reverse import graph, returned with depths and a file-level scope statement.
- **Isolation** is one data-access module that every read and write goes through, plus Postgres row-level security. The app connects as a non-owner role.
- **Clients**: a React SPA on Vercel calls the FastAPI backend on Railway with a bearer session token. A stdio MCP adapter on the developer's machine forwards `ask_repo` and `analyze_impact` to the same REST routes with a personal access token (see Complexity Tracking).

Every technical choice is recorded with its alternatives in [research.md](research.md). The conflicts between the spec, PRD, and constitution, and the default the plan uses for each, are listed at the top of that file for the owner to confirm.

## Technical Context

**Language/Version**: Python 3.12 (backend, worker, MCP adapter). TypeScript 5.x in strict mode on Node.js 22 LTS (frontend).

**Primary Dependencies**: Backend: FastAPI ≥ 0.115, Uvicorn, SQLAlchemy 2.x, Alembic, `pgvector` (Python), psycopg 3, GitPython, httpx, detect-secrets, py-tree-sitter with `tree-sitter-javascript` and `tree-sitter-typescript`, `voyageai`, `google-genai`, `mcp` (FastMCP). Frontend: React, Vite, Tailwind CSS, openapi-typescript.

**Storage**: PostgreSQL 16 with pgvector (Railway managed Postgres). Embeddings are `vector(1024)`. Repository content is stored only in the owning user's rows.

**Testing**: pytest with httpx ASGI transport. Fake Voyage, Gemma, and GitHub clients, so CI makes no paid or live calls. Isolation, RLS, deletion, and public-only tests run against a real Postgres with pgvector (Docker service in CI). Ruff, gitleaks, an `openapi-typescript` diff check, and a strict `tsc` build. Live model tests and the citation evaluation run on `main` only.

**Target Platform**: Railway runs two services from one backend image (`api` and `worker`) plus managed Postgres. Vercel serves the static frontend. The MCP adapter runs on developer machines.

**Project Type**: Web application: SPA, REST API, background worker, and MCP stdio adapter.

**Performance Goals**: 100 files indexed in ≤ 30 s and 500 files in ≤ 2 min (submission to `done`). `/ask` p95 under 8 s excluding cold start. 95% of questions answered within 8 s (SC-002).

**Constraints**: Public repositories only. Visibility checked without credentials. No secret value, repository content, or unhashed owner ID in logs or responses. Owner ID taken only from verified identity. PRD 8.1 limits: 2,000 files, 100 MB, 500 KB per file, 5 repositories per user, 20 questions per minute, top-K 8, 1,500-character chunks, 150-character overlap. GitHub unauthenticated REST quota is 60 requests per hour per IP. Relevance thresholds come from the evaluation set and must be configured before production starts.

**Scale/Scope**: MVP demo and small user base. One API replica and one worker replica. At most 5 repositories per user and 2,000 files per repository, so the largest single repository holds on the order of 10⁴ chunks.

## Constitution Check

*Gate before Phase 0: PASS. Re-check after Phase 1 design: PASS. One justified deviation is recorded in Complexity Tracking.*

| Principle | How the plan satisfies it | Status |
|-----------|---------------------------|--------|
| I. Owner Isolation | All reads and writes to `repositories`, `chunks`, staging tables, `dependency_links`, `index_jobs`, and `api_tokens` go through `app/db/access.py`, which adds `owner_id` and `repo_id` predicates. Each transaction sets `app.owner_id`. RLS is enabled on those tables; the app role is neither superuser nor owner (research R3). `owner_id` comes only from session or PAT. Body `owner_id` is ignored. Publish and delete transactions live in `access.py`, not a separate module. Isolation tests call every read function (SC-027). Two named exceptions, stated in constitution 2.0.1 Principle I: `claim_next_job()` (worker claim, returns job, owner, and repo IDs only) and `token_by_hash()` (PAT lookup, returns owner ID and revocation status only). | PASS |
| II. Public Repositories Only | The visibility check (unauthenticated GitHub REST) runs synchronously in `POST /ingest`, before any job row exists. Private and missing both return `repo_not_public` (404) with a byte-identical body. Clones use no credentials. Re-indexing repeats the check. Tests cover both URL types and assert no clone call. | PASS |
| III. Read-Only Access | The code makes no GitHub write calls. The sign-in app has no repository permissions. Deletion changes only database rows. Clone directories are removed in `finally`. | PASS |
| IV. Secrets Never Leak | The credential-filename rule runs on the path before any open call. detect-secrets runs before chunking. Only path and reason are recorded. Logs use an explicit field allowlist. The GitHub user token is used once for `/user` and discarded. Symlinks are never followed, so a clone cannot make the server read its own files (research R8). | PASS |
| V. Grounded, Cited Answers | Retrieve first, then generate. Citations map to retrieved chunk indices, so none can be invented. No valid citation leads to the fallback. Confidence is computed server-side from the top score. Retrieved content is a delimited data block. The model has no tools. Impact responses carry `analysis_scope: file_level` and the scope note. An unknown file returns 404. | PASS |
| VI. Atomic Indexing | The worker writes to staging tables. One publish transaction swaps them in and marks the repository ready. Failure rolls back and deletes staging rows. The worker is a separate process, and lease-based requeue survives crashes. Deletion removes all owner-and-repo rows in one transaction. | PASS |
| Technology: backend | FastAPI with Uvicorn. uv with `pyproject.toml` and `uv.lock`. No `requirements.txt`. | PASS |
| Technology: storage and models | Postgres with pgvector. `voyage-code-3` at 1,024 dimensions. `gemma-4-26b-a4b-it` in one config constant, matched to the README by a test (SC-028). | PASS |
| Technology: chunking | `ast` for Python and tree-sitter for JS and TS. No RAG framework. | PASS |
| Technology: service layer | REST routes and MCP tools share `services/`. The MCP adapter calls the REST routes with the user's PAT, as permitted by constitution 1.1.0. | PASS |
| Technology: frontend | React, TypeScript, Vite, and Tailwind. Static build. All calls go through `src/api/client.ts`. | PASS |
| Technology: CORS | `CORSMiddleware` with the exact production origin and an anchored regex for `https://<project>-*.vercel.app`. Auth on every data route; the only exceptions are the three sign-in routes, which create the credential (research conflict 9, resolved). | PASS |
| Technology: logs and usage | JSON log per job and question with HMAC-hashed owner ID. Usage stored on each job. | PASS |
| Workflow | Ruff with pre-commit. CI runs lint, tests, type-generation check, strict TS build, and gitleaks. Isolation and deletion tests run in CI. | PASS |

## Project Structure

### Documentation (this feature)

```text
specs/001-repomind-mvp/
├── spec.md
├── plan.md                  # this file
├── research.md              # Phase 0: conflicts for owner, decisions R1–R26, spike items S1–S6
├── data-model.md            # Phase 1: tables, states, publish transaction, access functions
├── quickstart.md            # Phase 1: run-and-check guide
├── contracts/
│   ├── rest-api.md          # Phase 1: REST routes, errors, status codes
│   └── mcp-tools.md         # Phase 1: ask_repo and analyze_impact
├── checklists/
│   └── requirements.md
└── tasks.md                 # NOT created here (produced by /speckit-tasks)
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml, uv.lock, alembic.ini, Dockerfile
├── app/
│   ├── main.py              # app factory, CORS, router registration
│   ├── config.py            # env settings; refuses production start without thresholds
│   ├── api/                 # routes: auth, tokens, ingest, jobs, repos, ask, impact
│   ├── api/deps.py          # principal dependency: session or PAT → owner_id
│   ├── api/export_openapi.py # prints the OpenAPI schema for the frontend type-generation check
│   ├── services/            # shared service layer used by the REST routes
│   ├── ingestion/
│   │   ├── clone.py         # shallow clone, no credentials, temp dir cleanup
│   │   ├── discovery.py     # walk, extension and folder rules, symlink refusal, limits
│   │   ├── secrets.py       # credential filename rule; detect-secrets wrapper
│   │   ├── chunking/        # python_ast.py, js_ts_tree_sitter.py, text_windows.py
│   │   ├── imports/         # python.py, js_ts.py, tsconfig.py (JSONC)
│   │   └── pipeline.py      # orchestrates one job; writes staging rows
│   ├── retrieval/           # search.py (via db/access), answer.py (prompt, citation mapping, confidence)
│   ├── impact/              # graph.py (BFS), explain.py
│   ├── db/
│   │   ├── models.py        # table definitions
│   │   ├── session.py       # engine; SET LOCAL app.owner_id per transaction
│   │   ├── access.py        # the one owner-filter module; includes publish and delete transactions
│   │   └── migrations/      # Alembic; RLS policies and claim_next_job() function
│   ├── jobs/
│   │   ├── queue.py         # claim, lease renewal, reaper
│   │   └── worker.py        # entry point: python -m app.jobs.worker
│   ├── auth/
│   │   ├── github_oauth.py  # sign-in; discards the user token
│   │   ├── sessions.py      # signed session tokens, expiry
│   │   ├── api_tokens.py    # rmpat_ generation, SHA-256 hashing, revocation
│   │   └── codes.py         # single-use login codes (auth_codes)
│   ├── github/client.py     # unauthenticated public visibility check
│   ├── llm/
│   │   ├── embeddings.py    # voyage-code-3, query and document input types
│   │   └── generation.py    # gemma-4-26b-a4b-it, pinned model constant
│   ├── ratelimit.py         # per-owner sliding window, 20 questions per minute
│   ├── observability/
│   │   ├── logging.py       # JSON formatter, allowlisted fields
│   │   └── hashing.py       # HMAC owner hashing
│   └── mcp/
│       └── server.py        # FastMCP stdio adapter: ask_repo, analyze_impact
├── tests/
│   ├── unit/                # chunking, imports, secrets, discovery, thresholds, citation mapping
│   ├── api/                 # REST contract with fakes; auth on every route; CORS; limits
│   ├── isolation/           # owner isolation, RLS, deletion, publish atomicity (real Postgres)
│   ├── public_only/         # private and missing refusal; no clone call
│   └── fakes/               # fake Voyage, Gemma, GitHub clients behind Protocols
└── evals/                   # benchmark question sets; run_eval.py (main only)

frontend/
├── package.json, vite.config.ts, tsconfig.json (strict), tailwind.config.js
└── src/
    ├── api/
    │   ├── client.ts        # the single typed client; reads VITE_API_BASE_URL
    │   └── schema.gen.ts    # generated by openapi-typescript
    ├── components/          # RepoList, RepoUrlForm (with authorization checkbox), JobStatus,
    │                        # ChatPanel, CitationViewer, ImpactPanel, DeleteRepoButton, RetentionNotice
    ├── App.tsx
    └── main.tsx

.mcp.json                    # MCP config: variable names only, no secret values
.github/workflows/ci.yml     # lint, tests, type-gen check, strict TS build, gitleaks; evals on main
.pre-commit-config.yaml      # ruff and tests on commit
docker-compose.yml           # local Postgres with pgvector
README.md                    # env var names, GitHub App setup, pinned model IDs, retention note
```

**Structure Decision**: The web application layout from PRD section 12, with the worker in the backend package as a second entry point, so ingestion and retrieval code is written once. The MCP server is a thin stdio adapter: it has no retrieval or ingestion logic. Frontend components never call the network directly; only `src/api/client.ts` does.

## Complexity Tracking

> Resolved by constitution 1.1.0 (MCP bullet) and the PRD FR-30 amendment. The entry below is kept as the record of the decision.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| The MCP server calls the REST routes, not the service layer directly. The constitution says MCP "MUST call the same service layer as the REST routes", and PRD FR-30 says the same. | FR-27 requires stdio transport, so the MCP process runs on the developer's machine. Calling the service layer from there would need the database credentials and the Gemma and Voyage keys on every developer machine. That breaks constitution IV and the rule that `.mcp.json` holds no secrets. The adapter adds no retrieval logic, so the no-duplication rule still holds. | Streamable-HTTP MCP inside the backend avoids the adapter but changes FR-27. Local in-process service calls put server secrets on developer machines. **Resolved** by constitution 1.1.0 and the PRD FR-30 amendment (research conflict 2). |

## Phase 0 and Phase 1 status

- **Phase 0** ([research.md](research.md)): every Technical Context item is resolved. No `NEEDS CLARIFICATION` remains. Ten conflicts or gaps are listed for the owner, each with a default. Six spike items (S1–S6) check external facts that could not be verified in this pass: the GitHub quota, Railway RLS behaviour, the Gemma API surface, detect-secrets false positives, `.mcp.json` variable expansion, and Voyage limits. Spikes must run before the tasks that depend on them.
- **Phase 1** ([data-model.md](data-model.md), [contracts/rest-api.md](contracts/rest-api.md), [contracts/mcp-tools.md](contracts/mcp-tools.md), [quickstart.md](quickstart.md)): produced. The post-design constitution re-check passed with no new violations.
