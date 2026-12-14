<!--
SYNC IMPACT REPORT (temporary review scratch; remove this comment before committing)

Version change: 3.0.0 -> 4.0.0 (MAJOR).
Reason: redefines the Principle V rule that the model has no tools. The model may now call a fixed set
of read-only, owner-scoped repository tools, within a round limit. Under the versioning policy, a
redefinition of a rule is MAJOR. Owner: if you consider this an expansion of guidance, set 3.1.0 instead.
Amendment pending owner approval before merge (Governance, amendment procedure).

Modified content (2026-12-14), version 4.0.0:
- Principle V, tool bullet: the model MUST NOT have repository-acting tools is replaced by an allowance
  for three read-only tools (search_code, read_file, list_dependents), with the owner and repository
  server-fixed, no writes, data delimiting, and a round cap.
- Technology and Operational Constraints, generation bullet: now `anthropic/claude-haiku-5.5` through OpenRouter (replaces Gemma on Google AI Studio). Repository content is sent to OpenRouter. OpenRouter Gemma added as a fallback when Google AI Studio is unavailable. Repository content sent to OpenRouter leaves Google AI Studio, so this is a data-handling change. Approved by the user in conversation; the amendment procedure still applies before merge.
- Technology and Operational Constraints, embeddings and testing bullets: `voyage-code-3` replaced by
  OpenRouter `openai/text-embedding-3-small` (1,024 dimensions). Same pending amendment as Principle V.
- Dependent artifacts: docs/PRD.md (prompt-injection and embedding rows), specs/002-agent-tools/.

Earlier report, version 3.0.0 (2026-12-12):
Reason: removes a governance rule. The MCP bullet in Technology and Operational Constraints is deleted
(the MCP server, its REST-only calling rule, and its no-credentials and no-import requirements). Removal
of a rule is a backward-incompatible change under the versioning policy, so it is MAJOR. Owner: if you
consider removing a constraint that no longer applies to be MINOR, set 2.1.0 instead.

Modified content (2026-12-12), version 3.0.0:
- Technology and Operational Constraints, MCP bullet: removed (the product has no MCP server).
- Technology and Operational Constraints, CORS bullet: narrowed to the configured web frontend origin
  (the Vercel preview pattern is removed). Rejection of other origins and auth on every call are unchanged.
- Technology and Operational Constraints, storage and frontend bullets: hosting wording removed
  ("managed Postgres"; "redeploys" becomes "restarts"; "deployed as a static build" becomes "built as a
  static bundle"). No requirement strength changed.
- Principles I through VI: unchanged.

Added sections: none. Removed sections: none.

Prior versions: 2.0.1 (2026-12-08, Principle I write-scope wording), 2.0.0 (2026-12-08, Principle I
named exceptions), 1.1.0 (2026-12-07, MCP bullet). The scratch reports for those versions were removed.

Dependent artifacts (3.0.0), edited in the same change: README.md, docs/PRD.md, specs/001-repomind-mvp/
(spec.md, plan.md, research.md, data-model.md, quickstart.md, contracts/rest-api.md,
checklists/requirements.md, tasks.md), to remove MCP and hosting content.
Principle I text is unchanged, so the "constitution 2.0.1" citations of its exceptions in code comments and
spec files still point at the text they describe.
Deferred TODOs: none.
-->

# RepoMind Constitution

## Core Principles

### I. Owner Isolation (NON-NEGOTIABLE)

- Every vector search, graph query, and job-table read or write MUST go through the single shared
  data-access function that applies the `owner_id` and `repo_id` filters. Call sites MUST NOT build
  these filters themselves.
- `owner_id` MUST be derived only from the verified session or API token. Request bodies MUST NOT
  supply or override it.
- Row-level security MUST be enabled on the chunk, import-graph, and job tables as a second layer.
- Indexed code MUST be stored only in the owning user's rows.
- Two named functions are the only exceptions to the owner-filter rule, because each runs before an
  owner is known or to find work for the worker:
  - `claim_next_job()` MAY read queued job rows and rows with expired leases across owners. In the
    same call it MAY update only the status, lease, and attempt count of those rows: requeue an
    expired-lease job, fail it with reason `interrupted` when its attempts are exhausted, and claim and
    lock one queued job. It MUST return only the job ID, owner ID, and repository ID of the claimed
    job. It MUST NOT return repository content, chunks, or any other owner's data. Only the worker process MAY call
    it. After a claim, the worker MUST perform every further read and write for that job through
    owner-filtered access functions with `app.owner_id` set to the job's owner.
  - `token_by_hash()` MAY look up an API token row by its hash across owners, because authentication
    runs before the owner is known. It MUST return only the owner ID and revocation status. It MUST
    NOT be called by the worker.
  No other cross-owner read or write is permitted.

**Rationale:** Cross-user leakage is a privacy breach. One enforced filter path makes isolation
testable instead of dependent on each call site being correct. The two exceptions exist because a
worker cannot find work, and an API request cannot be authenticated, without a lookup that is not yet
scoped to an owner. Each exception is kept as narrow as the function allows.

**Verification:** A CI test in which user A indexes a repository and user B queries it MUST return
zero chunks. CI MUST also test each exception: `claim_next_job()` run for a queued job owned by user A
returns exactly the three permitted fields and locks the row, and `token_by_hash()` returns exactly
the owner ID and revocation status.

### II. Public Repositories Only (NON-NEGOTIABLE)

- RepoMind MUST accept only public GitHub repositories for indexing and answering. Private
  repositories MUST NOT be read, cloned, indexed, or answered.
- Visibility MUST be checked before cloning, without user credentials. A missing or private
  repository MUST receive the same `repo_not_public` response, so that private repositories are not
  confirmed to exist.
- Public repositories MUST NOT require a GitHub App installation, organization approval, or any
  GitHub repository permission.
- Indexed data MUST be served from the stored index. Visibility is checked at ingestion and
  re-ingestion only. A repository that becomes private after indexing is refused on re-ingestion,
  and its stored data remains until its owner deletes it.

**Rationale:** Restricting scope to public code keeps the privacy risk low and removes the need for
GitHub access checks, installation flows, and stored user tokens. A public-only rule is simple to verify.

**Verification:** Automated tests MUST cover a private repository URL and a missing repository URL,
both returning `repo_not_public`, and MUST confirm that no repository was cloned in either case.

### III. Read-Only Access to Source Repositories

- RepoMind MUST only read code. It MUST NOT edit files or write to any GitHub repository.
- The GitHub sign-in grant MUST request no repository permissions. Any request for a repository read
  or write permission violates this constitution.
- Deleting a repository's data MUST affect only RepoMind's stored data. The GitHub repository MUST
  NOT be changed.
- Clones are temporary. A clone MUST be deleted when its ingestion job ends, including on failure.

### IV. Secrets and Credentials Never Leak (NON-NEGOTIABLE)

- Files whose names match `.env*`, `*.pem`, `id_rsa*`, `credentials.json`, or `*.key` MUST NOT be
  read.
- All other eligible files MUST be scanned for secrets before chunking. A file with a detected secret
  MUST be excluded and reported with reason `secret_detected`.
- Secret values, repository content, and unhashed owner IDs MUST NOT appear
  in logs, error messages, or API responses. Owner IDs in logs MUST be hashed.
- No GitHub access token MUST be stored after sign-in. Clones of public repositories use no
  credentials, and no credential MUST be written to git config or logs.
- The GitHub App client secret, the session signing key, and all model and embedding API keys MUST
  exist only in server environment variables and CI secrets. The browser MUST NOT receive any of them.

**Rationale:** A secret that enters the index, a log, or a response is effectively published. These
rules are enforced before data leaves the clone, not after.

### V. Grounded, Cited, Scope-Honest Answers

- Every answer MUST cite at least one file path with a line range, taken from the retrieved chunks.
- When the top retrieval score is below the minimum threshold, the response MUST be exactly
  `I don't have enough information in this repo.`
- Every non-fallback answer MUST carry a confidence of `high` or `low`, computed from the two tuned
  thresholds.
- Retrieved repository content MUST be passed to the model as data, never as instructions. The model
  MAY call only the read-only repository tools in `app/agent/tools.py` (search indexed passages, read a
  file's indexed passages, get a repository overview, list dependents). Each tool MUST read through `app/db/access.py` with the
  owner and repository fixed by the server, MUST NOT write, and MUST NOT return content outside the
  index. Tool results MUST be delimited as data. Each request MUST stop after a fixed number of tool
  rounds, and tools MUST be withheld after that limit.
- Impact analysis MUST state, in both the API response and the UI, that it is file-level only. It
  MUST NOT claim function-level or call-graph precision.
- Impact analysis for a file that is not in the index MUST return HTTP 404 and MUST NOT guess.

**Rationale:** An invented or uncited answer destroys trust. The PRD's citation target (80%) and
fallback target (100%) are measured, so these rules are testable.

### VI. Atomic Indexing and User-Controlled Data

- A repository MUST NOT be queryable until all of its chunks and import-graph rows are written.
- Ingestion MUST write to staging tables and MUST mark the repository ready only after the whole
  ingestion succeeds. A failed job MUST leave no partial index visible to queries.
- Ingestion MUST run in a worker process, not the API process, so that a backend restart does not
  lose jobs.
- Users MUST be able to see their indexed repositories and to delete all of their data for a
  repository. Deletion MUST remove chunks, embeddings, import-graph rows, and job records for that
  owner and repo, and MUST complete only when every store confirms it.
- A follow-up query for a deleted repository MUST return no results.
- The product MUST tell users that indexed data persists until they delete it.

## Technology and Operational Constraints

- The backend MUST use FastAPI with Uvicorn. Python dependencies MUST be managed by uv through
  `pyproject.toml` and `uv.lock`. A `requirements.txt` MUST NOT be added.
- Storage MUST be PostgreSQL with pgvector. Indexed data MUST survive backend and worker restarts.
- Generation MUST use `anthropic/claude-haiku-5.5` through OpenRouter, the only chat model. Its model ID MUST be pinned in `app/config.py` (`GENERATION_MODEL`) and matched to the README by a test.
- Chunking MUST be custom and structure-aware: `ast` for Python, tree-sitter for JavaScript and
  TypeScript. A RAG framework MUST NOT be adopted.
- All model and embedding calls MUST happen in the backend.
- The frontend MUST be a React, TypeScript, and Vite single-page app with Tailwind CSS, built as a
  static bundle with no server-side code. It MUST call the backend only through the single typed
  client in `src/api/`.
- CORS MUST allow only the configured web frontend origin. Every other origin MUST be rejected. Authentication MUST still be
  required on every call.
- Each ingestion job and each question MUST emit a structured log containing timestamp, hashed owner
  ID, repository ID, duration, and outcome.
- Token and embedding usage MUST be recorded per ingestion job so that the cost per repository is
  observable.

## Development Workflow and Quality Gates

- Product scope is defined in `docs/PRD.md`. Each feature MUST have a Spec-Kit spec, plan, and
  tasks under `specs/` before implementation begins.
- An implementation plan MUST include a constitution check against Principles I through VI before
  tasks are generated.
- Ruff lint MUST pass. Pre-commit MUST run lint and tests on commit and MUST block a commit when a
  test fails.
- CI MUST run lint, tests, a generated-type check, a strict TypeScript build, and secret scanning
  (gitleaks) on every push. `main` MUST stay green.
- Unit and API tests MUST mock the Google AI Studio, OpenRouter, and GitHub clients. CI MUST NOT call paid model
  APIs or GitHub with real credentials.
- Live model tests and the citation evaluation MUST run only on `main`, using CI secrets.
- Owner-isolation and deletion tests MUST run in CI and MUST pass on
  every change.
- Generated API types MUST match the current FastAPI OpenAPI schema. CI MUST fail when they diverge.
- The frontend MUST build with strict TypeScript. The build MUST fail on any type error.
- Indexing time and `/ask` p95 latency MUST be measured on benchmark repositories before the MVP is
  declared shipped.

## Governance

This constitution supersedes other project practices. Where `docs/PRD.md` conflicts with a principle,
the principle governs, and the PRD MUST be amended to match.

**Amendment procedure:** A proposed amendment MUST be made as a change to
`.specify/memory/constitution.md`. It MUST include a Sync Impact Report that lists the affected
principles and dependent templates. The project owner MUST approve the amendment before it is merged.

**Versioning policy:** This constitution uses semantic versioning.
- MAJOR: a backward-incompatible removal or redefinition of a principle or governance rule.
  Weakening a NON-NEGOTIABLE principle is always MAJOR.
- MINOR: a new principle or section, or materially expanded guidance.
- PATCH: clarification, wording, typo fixes, or non-semantic refinement.

Each amendment MUST update the version line and the Last Amended date (ISO format, YYYY-MM-DD).

**Compliance review:** Every pull request MUST be checked against Principles I through VI. Reviewers
MUST check the diff for owner filters, GitHub permission scopes, log contents, and secret handling.
Any change that departs from a principle MUST be justified in the pull request description and
MUST NOT be merged without an amendment.

**Version**: 4.0.0 | **Ratified**: 2026-12-07 | **Last Amended**: 2026-12-14
