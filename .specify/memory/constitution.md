<!--
SYNC IMPACT REPORT (temporary review scratch; remove this comment before committing)

Version change: 2.0.0 -> 2.0.1 (PATCH).
Reason: states the write scope of the existing `claim_next_job()` exception (status, lease, and attempt
count of queued and expired-lease rows, including requeue and fail-on-expiry). The reaper is folded into
that function, so no new exception is added. Owner: if you consider this a widening of Principle I,
it is a MAJOR bump under the versioning policy instead.

Modified content (2026-12-08), version 2.0.1:
- Principle I: the `claim_next_job()` bullet now states the write scope. The separate reaper is removed
  from the design; expired leases are handled inside the claim function.

Modified content (2026-12-08), version 2.0.0:
- Principle I, Owner Isolation: added a bullet naming two exceptions to the owner-filter rule:
  `claim_next_job()` (the worker's cross-owner job claim) and `token_by_hash()` (PAT lookup before
  the owner is known). Each is limited to the fields and callers stated in the bullet. The
  Verification line now also requires tests for both exceptions.
- Principles II through VI and the Technology and Operational Constraints: unchanged.

Prior change (1.1.0, 2026-12-07):
- Technology and Operational Constraints, MCP bullet.
  Old: "The MCP server MUST call the same service layer as the REST routes and MUST NOT duplicate
  retrieval logic."
  New: the MCP server calls the backend's REST routes with the user's personal access token; it MUST
  NOT import retrieval, ingestion, or database code; it MUST hold no model or database credentials;
  it MUST NOT duplicate retrieval logic.
- Principles I through VI: unchanged. The new credential prohibition is consistent with Principle IV
  (model and embedding keys exist only in server environment variables).

Principles (no renames): I. Owner Isolation (NON-NEGOTIABLE); II. Public Repositories Only
(NON-NEGOTIABLE); III. Read-Only Access to Source Repositories; IV. Secrets and Credentials Never
Leak (NON-NEGOTIABLE); V. Grounded, Cited, Scope-Honest Answers; VI. Atomic Indexing and
User-Controlled Data.

Added sections: none. Removed sections: none.

Dependent artifacts (2.0.0), edited in the same change:
- specs/001-repomind-mvp/plan.md: Constitution Check, Principle I row (exceptions stated; open
  claim issue removed).
- specs/001-repomind-mvp/tasks.md: T064 (owner-decision flag removed; exception cited); T155a
  (the two exceptions are tested by their own assertions, not by the sweep).
- specs/001-repomind-mvp/research.md: worker claim note cites constitution 2.0.1 (reaper folded into the claim).
Checked, no change needed: docs/PRD.md (no owner-filter wording conflicts), data-model.md,
quickstart.md, contracts/.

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
  MUST NOT have tools that act on the repository.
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
- Storage MUST be PostgreSQL with pgvector on managed Postgres. Indexed data MUST survive backend
  redeploys.
- Generation MUST use `gemma-4-26b-a4b-it` on Google AI Studio, the only chat model. Its model ID MUST
  be documented in the README.
  Embeddings MUST use `voyage-code-3` (1,024 dimensions).
  Any model change MUST be documented in the README, and existing embeddings MUST be regenerated
  before they are compared with embeddings from a new model.
- Chunking MUST be custom and structure-aware: `ast` for Python, tree-sitter for JavaScript and
  TypeScript. A RAG framework MUST NOT be adopted.
- All model and embedding calls MUST happen in the backend. The MCP server MUST expose its tools by
  calling the backend's REST routes with the user's personal access token. It MUST NOT import
  retrieval, ingestion, or database code, MUST hold no model or database credentials, and MUST NOT
  duplicate retrieval logic.
- The frontend MUST be a React, TypeScript, and Vite single-page app with Tailwind CSS, deployed as a
  static build with no server-side code. It MUST call the backend only through the single typed
  client in `src/api/`.
- CORS MUST allow only the production Vercel origin and the preview pattern
  `https://<project>-*.vercel.app`. Every other origin MUST be rejected. Authentication MUST still be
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
- Unit and API tests MUST mock the Google AI Studio, Voyage, and GitHub clients. CI MUST NOT call paid model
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

**Version**: 2.0.1 | **Ratified**: 2026-12-07 | **Last Amended**: 2026-12-08
