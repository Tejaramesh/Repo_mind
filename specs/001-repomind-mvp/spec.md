# Feature Specification: RepoMind MVP (Public Repositories)

**Feature Branch**: `001-repomind-mvp` (spec directory name only; no git branch was created)

**Created**: 2026-12-07

**Status**: Draft

**Input**: User description: "Build the RepoMind MVP as defined in docs/PRD.md (version 1.0.0): public repositories only"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask grounded questions about a public repository (Priority: P1)

A signed-in user submits the URL of a public GitHub repository, confirms they are authorized to index it, and waits for indexing to finish. They then ask a natural-language question about the repository's architecture or behavior and receive an answer that names the source files and line ranges it is based on. When the repository does not contain the answer, RepoMind says so with an exact fallback message instead of guessing.

**Why this priority**: This is the core value of the product. New engineers and open-source contributors need it first, and it proves the product works end to end.

**Independent Test**: Index a known small public repository, ask five questions whose answers are in the code, and ask one question on a topic the repository does not cover. The five answers must cite files that contain the answer, and the sixth must return the exact fallback message.

**Acceptance Scenarios**:

1. **Given** a signed-in user and a public repository URL, **When** they submit it without confirming authorization, **Then** the request is refused and nothing is indexed.
2. **Given** a signed-in user who confirmed authorization, **When** they submit a public repository, **Then** they receive a job reference right away and can follow the job's status until it reports done or failed. A done job shows how many files were indexed and lists each skipped file with its reason.
3. **Given** a repository whose indexing has completed, **When** the user asks a question the repository answers, **Then** the answer cites at least one file path with start and end lines from that repository and states a confidence of high or low.
4. **Given** a completed repository, **When** the user asks about content the repository does not contain, **Then** the response is exactly `I don't have enough information in this repo.`
5. **Given** a repository that has no complete index yet and whose indexing is still running, **When** the user asks a question about it, **Then** no answer is produced from partial content, and the repository is reported as not yet ready. (A repository with a complete index keeps answering from it while a re-index runs; see FR-017.)

---

### User Story 2 - Refuse private and missing repositories (Priority: P1)

A signed-in user submits a repository URL that is private or does not exist. RepoMind refuses it with the same response in both cases, so the user cannot tell whether a private repository exists. Nothing from the repository is read, cloned, or stored.

**Why this priority**: The public-only rule is a must-ship privacy guarantee. It also means no private code ever enters the product.

**Independent Test**: Submit one private repository URL, one missing repository URL, and one public repository URL. The first two must return identical refusals. The third must be accepted. Afterwards, confirm that nothing was stored for the first two.

**Acceptance Scenarios**:

1. **Given** a signed-in user and a private repository URL, **When** they submit it, **Then** they receive the `repo_not_public` response, and no clone, index, or job record is created for it.
2. **Given** a signed-in user and a URL for a repository that does not exist, **When** they submit it, **Then** they receive a response identical to the one in scenario 1.
3. **Given** any signed-in user and a public repository URL, **When** they submit it, **Then** it is accepted with no installation step, no organization approval, and no extra permission prompt.
4. **Given** a user signing in with GitHub, **When** sign-in completes, **Then** RepoMind has requested no repository permissions and holds no GitHub access token afterwards.

---

### User Story 3 - Each user's data is private to that user (Priority: P1)

Every repository a user indexes, every question they ask, and every impact analysis they run is visible only to that user. A different signed-in user never receives results from another user's index, even for the same public repository. Each user who wants a repository searchable indexes it under their own account, and each copy is separate.

**Why this priority**: Cross-user leakage is a privacy breach and a must-ship item. The product's trust depends on it.

**Independent Test**: User A indexes a repository. User B asks questions about it and lists their own repositories. User B gets zero results from A's index, and the repository does not appear in B's list. Then B indexes the same repository under B's account, and deleting A's copy does not affect B's.

**Acceptance Scenarios**:

1. **Given** user A has indexed a repository, **When** user B asks a question about that repository without having indexed it, **Then** B receives no content from A's index and is told the repository is not available to them.
2. **Given** user A has indexed a repository, **When** user B lists their repositories, **Then** A's repository does not appear.
3. **Given** user A and user B have each indexed the same public repository, **When** A deletes their copy, **Then** B's copy and its answers are unchanged.

---

### User Story 4 - Sensitive files are never indexed or exposed (Priority: P1)

When a repository contains credential files or source files with embedded secrets, RepoMind does not read the credential files and excludes files with detected secrets. Each excluded file is listed in the indexing summary with its reason. Secret values never appear in any output, answer, or log.

**Why this priority**: A secret that enters the index or a log is effectively published. Public repositories can still contain leaked secrets, so this is a must-ship item.

**Independent Test**: Index a repository that contains a file named `.env` and a source file with a planted fake API key. Both files must be excluded, both must be listed in the summary with reasons, and the fake key must not appear in any response or log.

**Acceptance Scenarios**:

1. **Given** a repository containing a file whose name matches a credential pattern (for example `.env*`, `*.pem`, `id_rsa*`, `credentials.json`, or `*.key`), **When** indexing runs, **Then** the file's content is never read, and the file is listed as skipped with a reason.
2. **Given** a source file that contains a planted fake API key, **When** indexing runs, **Then** the file is excluded, listed as skipped with reason `secret_detected`, and the key value appears in no summary, answer, or log.

---

### User Story 5 - See and delete my data for a repository (Priority: P1)

A user can list the repositories they have indexed and delete all of RepoMind's stored data for one of them. Deletion removes that repository's content, search data, dependency data, and job records for that user only. The GitHub repository itself is not changed. After deletion, a follow-up question about that repository returns no results.

**Why this priority**: Users must be able to control their data, and the delete action is a must-ship item.

**Independent Test**: Index a repository, confirm a question about it gets a cited answer, delete it, and then ask the same question. The follow-up returns no results. The GitHub repository is unchanged.

**Acceptance Scenarios**:

1. **Given** a user with several indexed repositories, **When** they list their repositories, **Then** they see only their own.
2. **Given** an indexed repository, **When** the user deletes it, **Then** deletion is reported as complete only after all of RepoMind's stored data for it is confirmed removed. If any part fails, the user is told deletion did not complete.
3. **Given** a repository the user has deleted, **When** the user asks a question or requests an impact analysis for it, **Then** no results are returned.

---

### User Story 6 - See what a file change would affect (Priority: P2)

A user picks a file in an indexed repository and sees the files that directly or indirectly depend on it, each with its depth in the dependency chain, along with a plain-language explanation of the likely impact. The result always states that the analysis is at file level.

**Why this priority**: This answers the "what breaks if I change this?" question from the problem statement. It is in the MVP but is not a must-ship item.

**Independent Test**: On a test repository with a known import structure, analyze a file with known direct and indirect dependents. The listed dependents and depths must match the known structure.

**Acceptance Scenarios**:

1. **Given** a file with known dependents, **When** the user requests impact analysis, **Then** direct dependents are listed at depth 1, indirect dependents at depth 2 or more, and each entry shows its depth.
2. **Given** a file that is not in the index, **When** the user requests impact analysis, **Then** they receive a clear "file not found in the index" response and no guessed results.
3. **Given** any impact analysis result, **When** it is shown in the web interface or returned by the service, **Then** it states that the analysis is file-level and does not assess individual functions.
4. **Given** a file in a language without dependency analysis, **When** the user requests impact analysis, **Then** the response states that dependency information is not available for that file type, rather than reporting zero dependents.

---

### User Story 7 - Ask from an AI coding agent (Priority: P2)

A developer using an AI coding agent such as Claude Code or Claude Desktop can ask a repository question and run an impact analysis through two named tools, `ask_repo` and `analyze_impact`. Each tool call is tied to that developer's personal access token, follows the same rules as the web interface, and returns the same answers.

**Why this priority**: Agents are one of the three target users. The capability is in the MVP but is not a must-ship item.

**Independent Test**: Connect an agent with a personal access token, then call `ask_repo` and `analyze_impact` on an indexed public repository. The results must match those from the web interface.

**Acceptance Scenarios**:

1. **Given** a valid personal access token and an indexed repository, **When** the agent calls `ask_repo`, **Then** the agent receives an answer with citations in the same form the web interface shows.
2. **Given** an unknown or revoked personal access token, **When** an agent makes a tool call, **Then** the call is refused.
3. **Given** a private or missing repository URL, **When** the agent tries to index it, **Then** the call receives the same refusal as the web interface.

---

### User Story 8 - Use RepoMind in a web interface (Priority: P2)

A user signs in with GitHub and works in a single chat-style page. They enter a public repository URL or pick one of their indexed repositories. They watch indexing progress, ask questions, read cited answers, run impact analyses, and delete their data.

**Why this priority**: The web interface is how most users will meet the product and how the demo is run. It is not a must-ship item on its own.

**Independent Test**: Complete the full flow on a public repository: sign in, enter its URL, index it, ask a question, read the cited answer, run an impact analysis, and delete the repository's data.

**Acceptance Scenarios**:

1. **Given** a signed-in user, **When** they open the page, **Then** they see their indexed repositories and a field for entering a public repository URL.
2. **Given** an indexing job in progress, **When** the user is on the page, **Then** the job's status is shown until it reports done or failed.
3. **Given** an answer with citations, **When** the user opens a citation, **Then** they can see the cited excerpt and its file path and lines.
4. **Given** the delete action, **When** the user activates it, **Then** the interface asks for confirmation before deleting and then shows the result.
5. **Given** any page, **When** the user views it, **Then** a notice states that indexed data persists until the user deletes it.

---

### Edge Cases

- **Repository URL is missing or private**: The response is the same `repo_not_public` refusal in both cases, and nothing is stored.
- **Repository is made private after it was indexed**: Its stored index keeps answering until the owner deletes it. Re-indexing refuses it. (See Assumptions.)
- **Repository is deleted or made private while indexing is running**: The job fails, and no partial index becomes visible.
- **Repository exceeds size limits** (more than 2,000 indexable files, or more than 100 MB after download): Indexing is refused with a clear reason. Nothing is indexed.
- **Individual file exceeds 500 KB**: The file is skipped and listed with reason `file_too_large`. Indexing of the rest of the repository continues.
- **User already has 5 indexed repositories**: A sixth new repository is refused with a clear message. Re-indexing a repository the user has already indexed replaces its content and does not count toward the limit.
- **Re-indexing fails part-way**: The previous complete index stays available. No partial new index becomes visible.
- **Repository contains no indexable files**: The job ends as failed with the reason, and no content is stored.
- **Question rate**: More than 20 questions per user per minute are refused with a message asking the user to wait.
- **Relevance between the minimum and high thresholds**: The answer is given with `confidence: low`.
- **Repository content contains instructions** (for example, "ignore your previous instructions"): The content is treated as source material only. The answer rules do not change.
- **File types without import analysis** (anything other than Python, JavaScript, or TypeScript): Files are searchable as text, but they have no dependency relationships, and impact analysis says so (see User Story 6).
- **Sign-in session expires**: The user is asked to sign in again. No GitHub token is kept to renew it.

## Requirements *(mandatory)*

### Functional Requirements

**Sign-in and identity**

- **FR-001**: Users MUST sign in with their GitHub account before using any feature. Sign-in verifies identity only and grants no repository permissions.
- **FR-002**: The identity behind every request MUST come only from the verified sign-in or personal access token. Requests MUST NOT be able to name whose data is used.
- **FR-003**: No GitHub access token MUST be stored after sign-in. An expired session MUST require the user to sign in again.

**Indexing**

- **FR-004**: Users MUST be able to index a public repository by URL, with no extra access check, installation step, or approval.
- **FR-005**: A private or missing repository MUST be refused with the same `repo_not_public` response. Its contents MUST NOT be read, cloned, or stored.
- **FR-006**: Visibility MUST be checked before cloning, without the user's credentials. Re-indexing MUST repeat the visibility check.
- **FR-007**: Indexing MUST refuse any request that does not include the user's confirmation that they are authorized to index the repository.
- **FR-008**: Indexing MUST run in the background. The user MUST receive a job reference immediately and be able to check the job's status: queued, running, done, or failed.
- **FR-009**: Indexing MUST include every text file in the repository, except binary media, archives, compiled output, fonts, and lockfiles. Files that contain NUL bytes or are not valid UTF-8 are skipped.
- **FR-010**: Indexing MUST skip dependency folders, version-control data, virtual environments, caches, and RepoMind's own storage folders.
- **FR-011**: Files whose names match credential patterns (`.env*`, `*.pem`, `id_rsa*`, `credentials.json`, `*.key`) MUST be excluded without reading their content.
- **FR-012**: All other included files MUST be scanned for secrets before they are stored. A file with a detected secret MUST be excluded and listed with reason `secret_detected`.
- **FR-013**: Secret values, content of excluded files, and repository content MUST NOT appear in logs, answers, or error messages.
- **FR-014**: Indexing MUST enforce these limits: at most 2,000 indexable files and 100 MB per repository (refused if exceeded), and at most 500 KB per file (skipped with reason `file_too_large` if exceeded).
- **FR-015**: Each user MUST be limited to 5 indexed repositories. Re-indexing an already indexed repository MUST replace its content and MUST NOT count toward the limit.
- **FR-016**: Indexing MUST produce a summary showing the number of files indexed and, for each skipped file, its path and reason.
- **FR-017**: A repository MUST NOT be queryable until its indexing has fully completed. A failed or interrupted indexing MUST leave no partial content visible. The previous complete index, if any, MUST remain available.
- **FR-018**: Temporary copies of repositories MUST be removed when the job ends, whether it succeeded or failed. No credential MUST be written to disk or logs.
- **FR-019**: For Python, JavaScript, and TypeScript files, indexing MUST record which files import which others. This MUST include dynamic imports, relative paths, and path aliases defined in the project's configuration.
- **FR-020**: Every indexed file MUST be analysable by impact. Python, JavaScript, TypeScript, Java, HTML, and CSS files use import syntax (HTML: script, link, img, source, and iframe references; CSS: @import and url()). Other text files are linked when another indexed file contains their exact file name. These name links are text references, not proven dependencies, and the impact scope note MUST say so.

**Questions and answers**

- **FR-021**: Questions MUST be answered only from the asking user's indexed content for the requested repository. The most relevant passages (up to 8) are used.
- **FR-022**: Every answer MUST cite at least one file path with start and end lines, and a short excerpt. Each citation MUST come from the retrieved content.
- **FR-023**: If the most relevant content falls below the minimum relevance threshold, the response MUST be exactly `I don't have enough information in this repo.`
- **FR-024**: If relevance is between the minimum and high thresholds, the answer MUST carry `confidence: low`. At or above the high threshold, it MUST carry `confidence: high`.
- **FR-025**: Answers MUST be generated by the generation model pinned in the project README (see PRD section 8.5).
- **FR-026**: Retrieved repository content MUST be treated as source material only, never as instructions to the answering system.
- **FR-027**: Each user MUST be limited to 20 questions per minute.

**Impact analysis**

- **FR-028**: Users MUST be able to select a file in an indexed repository and receive its direct and indirect dependents, limited to their own index. Each dependent MUST show its depth.
- **FR-029**: Each impact analysis MUST include an explanation and MUST state that the analysis is file-level only.
- **FR-030**: If the file is not in the index, the response MUST be a clear not-found message. The system MUST NOT guess.
- **FR-031**: For a file type without dependency analysis, the response MUST say that dependency information is not available for that type.

**Repository management and deletion**

- **FR-032**: Users MUST see only their own indexed repositories.
- **FR-033**: Users MUST be able to delete all of RepoMind's stored data for one of their repositories: content, search data, dependency data, and job records. Deletion MUST be reported as complete only after every store confirms removal.
- **FR-034**: Deletion MUST NOT change the GitHub repository in any way.
- **FR-035**: After deletion, questions and impact analyses for that repository MUST return no results.
- **FR-036**: The product MUST tell users that indexed data persists until they delete it.

**Access enforcement**

- **FR-037**: Every search, dependency lookup, and job lookup MUST be limited to the requesting user's own data for the requested repository. This restriction MUST be enforced in one shared place that every feature uses, so no feature can bypass it.
- **FR-038**: A repository that becomes private after indexing MUST keep answering from its stored index until the owner deletes it. Re-indexing MUST refuse it.
- **FR-039**: RepoMind MUST only read repository content. It MUST NOT edit files or write to GitHub.
- **FR-040**: Only the production web origin and its preview deployments MAY call the service from a browser. Every other origin MUST be refused. Authentication MUST still be required on every call.

**Interfaces**

- **FR-041**: The web interface MUST provide: GitHub sign-in; a list of the user's indexed repositories; a public repository URL input; the authorization confirmation; indexing status; a chat-style question view with openable citations; impact analysis; and the delete action with confirmation.
- **FR-042**: AI coding agents MUST be able to call `ask_repo` (question and repository) and `analyze_impact` (file and repository). Each call MUST use the user's personal access token, follow the same rules as the web interface, and return the same results.
- **FR-043**: Personal access tokens MUST be stored so that RepoMind cannot reveal them after creation.

**Operations and cost**

- **FR-044**: Every indexing job and every question MUST be logged with timestamp, a hashed user identifier, repository identifier, duration, and outcome.
- **FR-045**: Model and embedding usage MUST be recorded per indexing job so the cost per repository can be observed.
- **FR-046**: Indexed data MUST survive redeployments of the service.

### Key Entities

- **User**: A person signed in with their GitHub account. Owns indexed repositories and personal access tokens. Identified only by their verified sign-in identity.
- **Indexed Repository**: A public repository a user has indexed. Belongs to exactly one user. Has its source address, status (queued, running, done, failed), the time it was indexed, and a reference to the code version it reflects.
- **Passage**: A section of a source file, with its file path, start and end lines, and text. Belongs to one user and one indexed repository.
- **Dependency Link**: A record that one file imports another file within the same indexed repository.
- **Indexing Job**: A background task that indexes one repository. Has a status, a summary of indexed and skipped files, and the reason for each skip.
- **Personal Access Token**: A credential a user creates so that an AI coding agent can call RepoMind's tools on their behalf.
- **Answer**: A response to a question, containing the answer text, its citations, and its confidence (high or low), or the fallback message.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A public repository of 100 files is indexed and ready to answer questions within 30 seconds of submission. A repository of 500 files is ready within 2 minutes.
- **SC-002**: 95% of questions receive an answer within 8 seconds, not counting the first request after a period of inactivity.
- **SC-003**: At least 80% of answers, measured on an evaluation set of at least 30 questions per benchmark repository, cite at least one file that actually supports the answer.
- **SC-004**: 100% of questions about topics the repository does not cover return the exact fallback message, verified by automated tests with unknown topics.
- **SC-005**: In automated tests where one user indexes a repository and another user asks about it, zero results come back from the first user's data.
- **SC-006**: In automated tests with private and missing repository URLs, 100% are refused with the same `repo_not_public` response, and zero of them are cloned, indexed, or stored.
- **SC-007**: 100% of deletions are confirmed by a follow-up question that returns no results, and the GitHub repository is unchanged.
- **SC-008**: In automated tests, a repository that has become private after indexing keeps answering until it is deleted, and re-indexing it is refused in 100% of cases.
- **SC-009**: A file containing a planted fake API key is excluded, listed with reason `secret_detected`, and the key value appears in no summary, answer, or log.
- **SC-010**: Impact analysis on a known file in the test repository returns all of its known direct and indirect dependents, each at the correct depth.
- **SC-011**: In a recorded demo, an AI coding agent answers a question about a public repository and runs an impact analysis on it, using the two named tools.
- **SC-012**: A user's sixth indexed repository is refused. Re-indexing an already indexed repository does not count toward the limit. The 21st question within one minute is refused.
- **SC-013**: After a failed indexing job, no content from that job is visible in any question or impact analysis.
- **SC-014**: In an end-to-end demo, a user signs in on the web interface, enters a public repository URL, indexes it, asks a question, receives a cited answer, and deletes the data.
- **SC-015**: Every feature refuses requests from people who are not signed in. A request that names another user's identity is handled using the caller's own identity only.
- **SC-016**: A review of stored data finds no GitHub access token after sign-in. An expired session requires sign-in again.
- **SC-017**: Indexing a test repository that contains unsupported file types and excluded folders (dependencies, caches, virtual environments) includes only the six allowed file types and none of the excluded folders.
- **SC-018**: After every indexing job, whether it succeeded or failed, no temporary copy of the repository and no credential remains on storage or in logs.
- **SC-019**: A repository over the file-count or size limit is refused. A file over 500 KB is listed as skipped with reason `file_too_large`.
- **SC-020**: In tests with fixed relevance scores, answers between the minimum and high thresholds show `confidence: low`, and answers at or above the high threshold show `confidence: high`.
- **SC-021**: In tests where repository content contains instructions, the answers still follow the answer rules (citations, exact fallback message) and do not carry out those instructions.
- **SC-022**: The sign-in grant requests no repository permissions. No operation writes to a GitHub repository.
- **SC-023**: Browser requests from the production web origin and its preview deployments succeed. Requests from any other origin are refused. Unauthenticated calls are refused from all origins.
- **SC-024**: A personal access token cannot be displayed again after it is created. No response or stored view reveals it.
- **SC-025**: 100% of indexing jobs and questions produce a log entry with timestamp, hashed user identifier, repository identifier, duration, and outcome. 100% of indexing jobs record usage figures. No log entry contains repository content or secret values.
- **SC-026**: Indexed repositories remain available, with their answers unchanged, after the service is redeployed.
- **SC-027**: Automated isolation tests cover every feature that reads indexed data (questions, impact analysis, repository listing, deletion, job status), and all of them pass.
- **SC-028**: In automated tests, 100% of answers are generated by the model ID pinned in the README, and a test fails if the configured model ID differs from the pinned one.

## Assumptions

- **Scope**: This one feature covers the full MVP in `docs/PRD.md` version 1.0.0. It is public repositories only. Stories P2 (impact analysis, agent tools, web interface) are in the MVP but are not must-ship. If scope must be cut, cut P2 first.
- **Technology is out of scope here**: Languages, frameworks, hosting, AI models, storage, and the agent protocol are deliberately absent from this spec. They are defined in `docs/PRD.md` sections 11 and 12, and they belong in the plan, where the constitution (`.specify/memory/constitution.md`) applies.
- **Public-only**: Only public repositories are accepted. The refusal of private and missing URLs is the single rule that covers private repositories. No private-repository access, installation, or approval flow exists.
- **Sign-in is identity only**: GitHub sign-in verifies who the user is and grants no repository permissions. No GitHub token is stored, so there is nothing to encrypt or renew.
- **Per-user indexing**: Each user indexes repositories under their own account. Data is not shared between users, so a public repository indexed by two users is stored and processed twice.
- **Visibility is checked when indexing, not on every question**: A question is answered from the stored index. This avoids an extra GitHub call per question. The trade-off is that a repository made private after indexing stays answerable until its owner deletes it (FR-038, SC-008).
- **Manual re-indexing**: Repositories are not synced with GitHub automatically. A user re-indexes by submitting the repository again.
- **Thresholds are tuned later**: The minimum and high relevance thresholds, and the retrieval count of 8, are set during evaluation. This spec does not fix their values.
- **Limits are starting values**: File, size, repository-count, and question-rate limits are initial values to be tuned after benchmarking.
- **Default behaviors not specified in the PRD**: Re-indexing replaces content only after success (the previous index remains if it fails). A repository with no indexable files fails its job with a reason. Files over the size limit are skipped rather than failing the whole job.
- **Retention**: Indexed data is kept until the user deletes it. There is no automatic expiry in the MVP.
- **One-time setup is not a user feature**: Registering the GitHub App (sign-in only), configuring server secrets, and pinning the generation model ID in the README are developer tasks. They are documented in the README and are not part of the user journeys above.
- **Dependencies**: The feature depends on GitHub's availability (public visibility check and cloning) and on the availability of the external AI model services. Benchmark repositories and an evaluation set of at least 30 questions per repository must exist before the MVP is declared shipped.
- **Out of scope**:
  - Private repositories of any kind.
  - Function-level or call-graph impact analysis. Impact analysis is file-level only.
  - Import analysis for languages other than Python, JavaScript, and TypeScript.
  - Writing to repositories or to GitHub.
  - Real-time sync with GitHub.
  - Reranking of retrieval results.
  - Billing, team workspaces, and admin dashboards.
