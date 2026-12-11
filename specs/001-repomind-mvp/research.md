# Phase 0 Research: RepoMind MVP (Public Repositories)

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Date**: 2026-12-07

Stack and numeric limits come from [docs/PRD.md](../../docs/PRD.md) sections 8 and 11 and are not re-decided here. This file records (a) conflicts and gaps between the spec, PRD, and constitution, each with the default the plan uses, and (b) the technical decisions the PRD leaves open.

External facts (GitHub quotas, Railway behaviour, the Gemma model's API surface, SDK details) were **not verified against live services** in this pass. They are listed under "Spike items" and must be checked before the affected task starts.

---

## Conflicts and gaps for the owner to confirm

Each item has a default that the plan already follows. If you change a default, the listed artifacts change with it.

1. **Re-indexing versus "not yet ready".** US1 scenario 5 says a repository whose indexing is still running is "reported as not yet ready". FR-017 and the edge case "Re-indexing fails part-way" say the previous complete index stays available.
   **Resolved (recommended default applied; US1 scenario 5 amended to say "no complete index yet")**: a repository with no complete index is not ready (`409 repo_not_ready`). A repository with a complete index keeps answering from it while a re-index runs. Affects [data-model.md](data-model.md) and [rest-api.md](contracts/rest-api.md).

2. **MCP transport versus "same service layer".** FR-27 requires stdio transport, so the MCP process runs on the developer's machine. The constitution (Technology and Operational Constraints) and PRD FR-30 say MCP tools call the same service layer as the REST routes. Read literally, a local stdio process cannot do that without holding database credentials and the Gemma and Voyage keys.
   **Resolved (constitution 1.1.0, PRD FR-30 amended)**: the stdio adapter calls the REST routes with the user's personal access token. It holds no keys and adds no retrieval logic. The constitution's MCP bullet now permits this pattern, so the plan's Complexity Tracking entry is closed. Affects [mcp-tools.md](contracts/mcp-tools.md).

3. **React files are not indexed.** FR-6 and FR-009 list `.py`, `.js`, `.ts`, `.md`, `.json`, `.yaml`, `.yml`. `.jsx` and `.tsx` are absent, so React component files are never read. This is likely to hurt demos on React repositories.
   **Default**: follow the PRD. Adding `.jsx` and `.tsx` requires amending the PRD and spec, so it is the owner's call.

4. **Repository status.** The spec's Indexed Repository entity has one status (queued, running, done, failed). A failed re-index must still leave the previous index answerable, so one field cannot carry both meanings.
   **Default**: two fields. `has_complete_index` (readiness for questions) and the latest job's status (display only). Affects [data-model.md](data-model.md).

5. **Visibility check quota.** PRD section 11 specifies the GitHub REST API for the public check. Unauthenticated REST calls share a limit of 60 requests per hour per IP address. All Railway traffic likely shares one egress IP, so every user's submissions draw on one budget.
   **Default**: keep the PRD's REST check. Spike S1 measures the real quota. If it blocks the demo, the fallback is a git smart-HTTP reference probe, which needs a PRD amendment.

6. **Size measurements the spec leaves undefined.** "More than 100 MB after download" and "more than 2,000 indexable files" do not say what is measured.
   **Default**: repository size is the on-disk size of the shallow clone, including `.git`, measured after clone. An "indexable file" is one that passes the extension and folder rules, counted before secret scanning and before the 500 KB check.

7. **Session transport.** The PRD does not say how the browser carries the session. The frontend is on a `vercel.app` origin and the API is on a Railway domain, so a cookie set by the API is third-party and often blocked.
   **Default**: a signed bearer session token sent in the `Authorization` header, held in memory and `sessionStorage`. If a shared parent domain becomes available, a cookie is an alternative. Affects [rest-api.md](contracts/rest-api.md) authentication.

8. **Deleting a repository while its job runs.** The spec is silent.
   **Default**: deletion sets `cancel_requested` on the active job and removes all owner-and-repo rows in one transaction. The worker's publish step re-checks the flag and rolls back. The job ends `failed` with reason `repo_deleted`.

9. **Unauthenticated health route.** The constitution says authentication is required on every call. Railway needs an unauthenticated health probe.
   **Resolved (owner chose option A)**: `GET /health` is removed. Every data route requires a credential; the three sign-in routes are the only exception, since they create the credential. Railway runs without a path-based health check; T151 verifies that restarts still work. If Railway requires a probe, reopen this conflict, which then needs a constitution amendment.

10. **Branch name.** The spec header names branch `001-repomind-mvp`, but no such git branch exists. The repository is on `main`. This does not block planning; the artifacts live under `specs/001-repomind-mvp/`.

---

## Decisions

### R1. Runtime and project tooling
- **Decision**: Python 3.12 for backend, worker, and MCP adapter. uv with `pyproject.toml` and `uv.lock`. FastAPI and Uvicorn. Ruff for lint. Node.js 22 LTS with TypeScript 5.x in strict mode for the frontend.
- **Rationale**: PRD section 11. Python 3.12 is supported by every chosen dependency.
- **Alternatives**: Python 3.11 (works, older). Poetry or pip with `requirements.txt` (the PRD forbids `requirements.txt`).

### R2. Database access and migrations
- **Decision**: SQLAlchemy 2.x Core (SQL expressions, no ORM relationship loading in the access layer), Alembic migrations, the `pgvector` Python package, and psycopg 3.
- **Rationale**: Row-level security needs `SET LOCAL` session variables, and vector distance operators and the publish transaction need explicit SQL. Alembic fits the PRD's `db/migrations` location.
- **Alternatives**: SQLModel (ties models to Pydantic and hides SQL). Raw psycopg with hand-written migrations (more boilerplate).

### R3. Postgres row-level security and database roles
- **Decision**:
  - Enable RLS on `repositories`, `chunks`, `staging_chunks`, `dependency_links`, `staging_dependency_links`, `index_jobs`, and `api_tokens`. Each has the policy `owner_id = current_setting('app.owner_id', true)`.
  - Every transaction starts with `SET LOCAL app.owner_id = :owner_id`.
  - The app connects as role `repomind_app`, which is neither a superuser nor the table owner. Migrations run as the owner role.
  - Do **not** use `FORCE ROW LEVEL SECURITY`.
  - Worker job claiming uses `claim_next_job()`, a `SECURITY DEFINER` function owned by the owner role. Because the owner bypasses RLS when RLS is not forced, the function can see queued jobs across owners. It returns the job, owner, and repo, and the worker sets `app.owner_id` for the rest of the job. Expired-lease reaping runs inside the same function, so no separate cross-owner reaper exists. This cross-owner read and its writes are a named exception in constitution 2.0.1 Principle I (with `token_by_hash()`); no other cross-owner read or write is permitted.
- **Rationale**: Railway's default `postgres` user is typically a superuser and bypasses RLS, so the app needs its own role. A forced policy would also block the owner-role claim function, which is why FORCE is off.
- **Alternatives**: Application-level filtering only (the PRD calls RLS a required second layer). A `BYPASSRLS` worker role (broader privilege than the one function needs).
- **Spike S2** must confirm this on Railway.

### R4. Vector search
- **Decision**: No vector index in the MVP. Retrieval is an exact cosine scan restricted by a btree index on `(owner_id, repo_id)`: `ORDER BY embedding <=> :q LIMIT 8`. Score is `1 - (embedding <=> :q)`.
- **Rationale**: An HNSW index with filters applied afterwards can return fewer than 8 rows for a small repository inside a large table. One repository is at most about 10^4 chunks, so an exact scan runs in milliseconds.
- **Alternatives**: HNSW with pgvector iterative scans (add when table size requires it). Partitioning by owner.

### R5. Staging and publish
- **Decision**: The worker writes to `staging_chunks` and `staging_dependency_links`, keyed by `job_id`. Publish is a single transaction:
  1. `SELECT ... FOR UPDATE` on the repository row. Abort if the repo is gone or `cancel_requested` is set.
  2. Delete the live `chunks` and `dependency_links` for (owner, repo).
  3. Copy staging rows into the live tables.
  4. Set `has_complete_index = true`, `indexed_commit_sha`, `indexed_at`, `file_count`.
  5. Set the job to `done` with its summary and usage.
  6. Delete the job's staging rows.
  Any failure rolls the transaction back, and a separate cleanup deletes staging rows and sets the job to `failed` with a reason.
- **Rationale**: Constitution VI requires staging tables. Under READ COMMITTED, readers see the old rows until commit, so the previous index stays available during a re-index. Everything lives in one database, so one transaction also satisfies "deletion is reported complete only when every store confirms".
- **Alternatives**: Generation-tagged rows in one table (fewer copies, but every read needs the extra filter, which adds risk). A shadow schema swap (more moving parts).

### R6. Job queue and worker
- **Decision**: `index_jobs` table. The worker loops on `claim_next_job()` (`FOR UPDATE SKIP LOCKED`), sets `lease_expires_at = now() + 2 minutes`, and renews the lease every 30 seconds during long steps. A reaper in the worker requeues `running` jobs whose lease expired while `attempts < 2`. Otherwise it fails them with reason `interrupted`. The API process never runs ingestion.
- **Rationale**: Constitution VI: a backend restart must not lose jobs. This needs no new infrastructure.
- **Alternatives**: Redis, RQ, or Celery (new infrastructure; the PRD specifies a database job table).

### R7. Public visibility check
- **Decision**: In the API process, before the job row is created, call `GET https://api.github.com/repos/{owner}/{repo}` with no `Authorization` header.
  - `200` with `private: false` means public. Continue.
  - `404` means private or missing. Respond `repo_not_public`.
  - `403` or `429` means rate-limited. Respond `503 visibility_check_unavailable`. This is not a refusal, and it must not be reported as one.
- The clone runs later in the worker, also without credentials. Re-indexing repeats the check at submission.
- Clones set `GIT_TERMINAL_PROMPT=0` so that git cannot prompt and hang.
- **Rationale**: FR-3, FR-41, and FR-5 need the same response for private and missing. GitHub returns 404 for both to unauthenticated requests.
- **Alternatives**: git smart-HTTP reference probe (avoids the REST quota but needs a PRD amendment). See S1.

### R8. Cloning and filesystem safety
- **Decision**: Shallow clone with GitPython: `depth=1`, `--no-tags`, `--single-branch`, no submodules, no credential helper, `GIT_TERMINAL_PROMPT=0`. The target is a fresh `tempfile.mkdtemp()` directory, deleted in a `finally` block.
  - Walk with `os.scandir`. Never follow symlinks. Record symlinks as skipped with reason `symlink`.
  - Before opening any file, resolve its path and confirm it lies inside the clone root.
- **Rationale**: A public repository can contain a symlink to a server path such as `/etc/...` or a home directory. Without these checks, indexing would read and store server files. This serves constitution III and IV and FR-018.
- **Alternatives**: None acceptable.

### R9. Discovery rules and skip reasons
- **Allowed extensions**: `.py`, `.js`, `.ts`, `.md`, `.json`, `.yaml`, `.yml`. Other files are out of scope and are not listed in the summary, to avoid noise.
- **Excluded folders**: `node_modules`, `.git`, `__pycache__`, `.venv`, `venv`, `.tox`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache`, any directory containing `pyvenv.cfg`, and a root-level `storage/`.
- **Skip reason codes** (listed in the summary):
  - `credential_filename` (name matches the credential patterns; content never read)
  - `secret_detected`
  - `file_too_large` (over 500 × 1024 bytes, checked with `stat` before reading)
  - `symlink`
  - `unreadable` (not valid UTF-8)
- **Repository-level refusals** (job `failed`, reason stored, nothing published):
  - `repo_too_many_files` (over 2,000 indexable files)
  - `repo_too_large` (over 100 MB clone size)
  - `no_indexable_files`
  - `repo_deleted` (cancelled by deletion)
  - `interrupted` (lease expired after max attempts)
- **Credential filename check** runs before any open call. `credentials.json` is `.json`, so it matches the filename rule before the extension rule.
- **Rationale**: FR-5 through FR-7, FR-11, FR-14, FR-16, and the edge cases.

### R10. Secret scanning
- **Decision**: detect-secrets with default plugins, through its Python API, applied to each allowed, non-credential file's content. Any hit excludes the file with reason `secret_detected`. The scanner's output is reduced to file path, plugin name, and reason. The secret value is never read into a log record, summary, or exception.
- **CI**: gitleaks runs on the repository itself.
- **Rationale**: FR-7 and FR-12.
- **Risk**: The default set includes entropy-based plugins, which can exclude minified or generated files (false positives). This fails safe: excluded files are listed in the summary, so users can see them. Spike S4 measures the rate on benchmark repositories.

### R11. Chunking
- **Decision**:
  - **Python**: `ast`. Each top-level function or class is a unit. Module-level code between units forms its own units.
  - **JavaScript and TypeScript**: py-tree-sitter with `tree-sitter-javascript` and `tree-sitter-typescript` (the `.ts` grammar). Top-level declarations are units, including exported ones.
  - **Markdown, JSON, YAML**: fixed line windows.
  - **Any unit over 1,500 characters** is split on line boundaries into pieces of at most 1,500 characters. Each piece after the first starts with the last 150 characters of the previous piece.
  - **Parse failure** (Python or JS/TS): fall back to line windows. The file is still indexed, and it has no import edges.
- Every chunk stores `file_path`, `start_line`, `end_line`, `content`, `commit_sha`, `indexed_at`, and its embedding.
- **Rationale**: FR-8 and FR-9.

### R12. Import graph
- **Decision**:
  - **Python**: walk `ast.Import` and `ast.ImportFrom` nodes, including relative levels. Resolve each dotted name to `pkg/mod.py` or `pkg/mod/__init__.py` inside the repository. Standard-library and third-party names produce no edge.
  - **JavaScript and TypeScript**: tree-sitter nodes for `import` declarations, `export ... from`, `require("literal")`, and `import("literal")`.
    - Relative specifiers resolve against the importing file's directory. Without an extension, probe `.ts`, `.js`, `/index.ts`, `/index.js` in that order.
    - Non-relative specifiers are matched against `compilerOptions.paths` (with `baseUrl`) from the root `tsconfig.json`. That file is parsed as JSONC, so comments and trailing commas are allowed.
    - Bare package names that do not resolve inside the repository produce no edge.
  - **Edge kinds**: `static`, `dynamic` (for `import()` and `require()`), `alias` (resolved through `paths`).
  - **Documented limitations**: non-literal dynamic imports are not linked. `extends` in `tsconfig.json` is not followed. Only the root `tsconfig.json` is read.
- **Rationale**: FR-19 and PRD FR-10.

### R13. Embeddings
- **Decision**: `voyage-code-3` at 1,024 dimensions through the `voyageai` SDK. `input_type="document"` for chunks and `input_type="query"` for questions. Batched requests. Retry with exponential backoff on 429 and 5xx. Token counts are summed into the job's usage record.
- **Rationale**: PRD section 8.5. Voyage recommends distinct input types for documents and queries.

### R14. Generation and the pinned model
- **Decision**: `google-genai` client on Google AI Studio. The model ID `gemma-4-26b-a4b-it` lives in one config constant, and the README states the same value. A unit test asserts the configured ID equals the README value, which satisfies SC-028.
  - Chunks and the question go in a delimited data block.
  - System rules go in the system instruction if the model accepts one; otherwise they are prepended to the user turn. Spike S3 decides which.
- **Rationale**: PRD FR-18 and FR-25.

### R15. Answer protocol
- **Decision**:
  1. Embed the question with `input_type="query"`.
  2. Retrieve the top 8 chunks for (owner, repo) by score (R4).
  3. If the top score is below `RETRIEVAL_MIN_SCORE`, return the fallback response without calling the model.
  4. Otherwise ask Gemma for JSON: `{"answer": string, "citations": [{"chunk_index": int}]}`, where `chunk_index` refers to numbered retrieved chunks. The server maps indices to file path, line range, and excerpt, so every citation comes from retrieved content.
  5. If the JSON fails to parse, retry once. If it fails again, return `503 answer_unavailable`. This is not the fallback, because the repository may contain the answer.
  6. Keep only citations with a valid index. If none remain, return the fallback response.
  7. Confidence is computed by the server: `high` if the top score is at or above `RETRIEVAL_HIGH_SCORE`, otherwise `low`.
- **Rationale**: FR-22 through FR-24, constitution V, and SC-021. Citations cannot be invented, and confidence is not model-controlled.
- **Config rule**: `MIN <= HIGH`. Production startup fails if either is unset.

### R16. Impact analysis
- **Decision**: Load the owner-and-repo reverse edges (`to_path` → `from_path`) from `dependency_links` and run breadth-first search from the target. Direct dependents are depth 1, and each further level is depth + 1. A visited set stops cycles, and each dependent appears once at its shortest depth. Results are sorted by depth, then path.
  - A file with no chunks for (owner, repo) returns `404 file_not_in_index`.
  - An extension outside `.py`, `.js`, `.ts` returns 200 with `dependency_info: "not_available"` and no dependents.
- **Explanation**: One Gemma call with the target's first chunks and the first ~1,500 characters of each dependent, under a fixed total budget. If the call fails, return dependents with `explanation: null` and `explanation_available: false`.
- **Rationale**: The graph is at most a few thousand edges, so in-memory BFS is simpler than recursive SQL and easier to test.

### R17. Authentication (identity only)
- **Decision**:
  1. `GET /auth/github/login` sets a signed `state` and redirects to GitHub. The GitHub App has no repository permissions.
  2. `GET /auth/github/callback` checks `state`, exchanges the code with the client secret via httpx, and calls `GET /user` with the user access token.
  3. The user access token is discarded at once. It is not stored, logged, or returned.
  4. Create or update the `users` row, with `owner_id` set to the numeric GitHub user ID.
  5. Create a single-use login code (60-second lifetime) stored hashed in `auth_codes`. Redirect the browser to the frontend with the code.
  6. `POST /auth/exchange` trades the code for a signed session token (HMAC with the server session key, 8-hour expiry). The code is deleted on use.
- **Session verification**: by signature and expiry, with no session table. Expired sessions return `401`, and the frontend asks the user to sign in again.
- **Rationale**: FR-001 to FR-003, SC-016. A token in a redirect fragment would show in browser history, so it is avoided.

### R18. API tokens (MCP)
- **Decision**: `POST /tokens` creates `rmpat_` followed by 32 random bytes in base64url. The token is shown once. Only its SHA-256 hash is stored. Revocation sets `revoked_at`. The `rmpat_` prefix lets gitleaks catch accidental commits.
- **Rationale**: FR-043 and PRD section 9. A fast hash is acceptable because the token is 256 bits of randomness, so a slow password hash is not needed.

### R19. CORS
- **Decision**: `CORSMiddleware` with `allow_origins=[FRONTEND_ORIGIN]` and `allow_origin_regex` for `https://<project>-*.vercel.app`, where `<project>` comes from config. The regex is anchored. `allow_credentials=False`, because auth is a bearer header. Every route still requires authentication.
- **Rationale**: FR-040, constitution technology constraints, SC-023.

### R20. Rate limiting
- **Decision**: In-process sliding window keyed by `HMAC(owner_id)`, allowing 20 questions per 60 seconds. Applied to `POST /ask` only, since the spec limits questions. Refusal is `429 rate_limited` with `Retry-After`.
- **Rationale**: One backend replica for the MVP. With more replicas the counter must move into Postgres.

### R21. Logging and owner hashing
- **Decision**: stdlib `logging` with a JSON formatter. Each event uses an explicit allowlist of fields: `event`, `ts`, `owner_hash`, `repo_id`, `job_id`, `duration_ms`, `outcome`, `reason`, and usage counts. `owner_hash = HMAC-SHA256(LOG_HASH_KEY, owner_id)`. Exception handlers log the exception class and reason code, never the message, because a message can contain repository text.
- **Rationale**: GitHub numeric IDs are small, so a plain SHA-256 can be reversed by enumeration. A keyed HMAC cannot. Constitution and PRD 8.6.

### R22. Frontend
- **Decision**: Vite, React, TypeScript (strict), Tailwind CSS. `openapi-typescript` generates `src/api/schema.gen.ts` from `/openapi.json`. `src/api/client.ts` is the only module that calls `fetch`, and it reads the base URL from `VITE_API_BASE_URL`. The footer shows the configured backend URL. The retention notice appears on every page. Answers render as plain text, not HTML.
- **Rationale**: FR-36, FR-37, FR-38, FR-35. Plain-text rendering removes an injection path from repository text.

### R23. MCP adapter
- **Decision**: The `mcp` SDK's FastMCP interface with stdio transport.
  - `ask_repo(question, repo_id)` calls `POST /ask`.
  - `analyze_impact(file_path, repo_id)` calls `POST /impact`.
  - Both send `Authorization: Bearer <REPOMIND_API_TOKEN>` and use `REPOMIND_API_BASE_URL`.
  - Output is plain text with citations as `path:start-end` and the file-level note for impact.
- `.mcp.json` names only environment variables. The adapter needs no Voyage or Gemma keys.
- **Rationale**: FR-27 to FR-31, and the Complexity Tracking entry in the plan. Spike S5 checks variable expansion in `.mcp.json`.

### R24. Limits and configuration
- **Decision**: PRD section 8.1 values, held in one config module. Retrieval thresholds `RETRIEVAL_MIN_SCORE` and `RETRIEVAL_HIGH_SCORE` come from environment variables. Production refuses to start if either is missing or if `MIN > HIGH`. Tests inject fixed values.
- **Rationale**: The spec leaves thresholds to the evaluation set (Assumptions), so the plan must not hard-code them.

### R25. Testing strategy
- **Decision**: pytest. Fakes for Voyage, Gemma, and GitHub sit behind `typing.Protocol` interfaces that are injected at app construction. API tests use `httpx.ASGITransport`. Isolation, RLS, deletion, publish, and public-only tests run against a real Postgres with pgvector, provided as a Docker service in CI and in `docker compose` locally. No test makes a network call.
- **Rationale**: Constitution requires mocked model and GitHub clients. RLS and publish atomicity cannot be tested without a real database.

### R26. Deployment configuration
- **Decision**: One backend Dockerfile in `backend/`, used by two Railway services:
  - `api`: `uvicorn app.main:app`
  - `worker`: `python -m app.jobs.worker`
  - Migrations run as a release step with `DATABASE_OWNER_URL`. The running services use `DATABASE_URL` for `repomind_app`.
- **Rationale**: Constitution VI requires a worker process, and separating the two URLs enforces R3.

---

## Spike items (verify before the dependent task)

| ID | Question | Why it matters | Blocks |
|----|----------|----------------|--------|
| S1 | From a Railway instance, how often does unauthenticated `GET /repos/{o}/{r}` hit the 60/hour limit? Do a private and a missing repo return identical 404 bodies? | Decides R7 and whether the PRD's REST check can carry the demo | Visibility-check task |
| S2 | On Railway Postgres, does a non-superuser `repomind_app` see RLS applied? Is pgvector available? | R3 correctness | Migration task |
| S3 | Does `gemma-4-26b-a4b-it` on Google AI Studio accept a system instruction? Is its JSON output reliable enough for R15 step 4? | Prompt placement and parse-retry rate | Answer task |
| S4 | False-positive rate of detect-secrets default plugins on benchmark repositories | Over-exclusion of files | Secret-scan task |
| S5 | Does Claude Code expand `${REPOMIND_API_TOKEN}` in `.mcp.json` `env`? | Token passing without secrets in config | MCP task |
| S6 | `voyage-code-3` default output dimension and per-request batch limits | Batch size and cost logging | Embedding task |

---

## Spike results (recorded during implementation)

- **S1 (partial, from a developer machine, not Railway)**: unauthenticated `GET https://api.github.com/repos/{owner}/{name}` reports `x-ratelimit-limit: 60`, so the 60/hour quota is confirmed. A missing repository returns `404` with body `{"message":"Not Found", ...,"status":"404"}`. A **private** repository could not be tested from here, so identical bodies are unverified. Still needed: rerun from Railway with one known private repository (T016, gates T084).
- **S2 (local only)**: on a local pgvector 16 container, role `repomind_app` (NOSUPERUSER, NOBYPASSRLS) sees only its own rows when `app.owner_id` is set, sees zero rows when it is unset, and the `SECURITY DEFINER` claim function owned by the table owner bypasses RLS as expected (FORCE is off). Pgvector is available. Still needed: the same check on Railway Postgres (T017, gates T151). T029 was applied against the local database only.
- **S3 (passed, developer machine)**: `gemma-4-26b-a4b-it` accepts a system instruction (`GenerateContentConfig.system_instruction`). 5 of 5 tiny JSON replies parsed. The API returns intermittent 503 "high demand" errors; the spike retries them. Tokens and billing were not measured.
- **S6 (passed, developer machine)**: `voyage-code-3` returns 1024-dimension vectors for documents and queries. A batch of 64 texts succeeded.
- **S4, S5**: not run. S4 needs the benchmark repositories. S5 needs a Claude Code session with the repomind server connected.
