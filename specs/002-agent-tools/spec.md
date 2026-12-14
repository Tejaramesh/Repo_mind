# Feature Specification: Read-Only Repository Tools for Ask and Impact

**Feature Branch**: not created (working tree on `test`)
**Status**: Implemented; verification pending (see Tasks). Depends on the Principle V amendment in `.specify/memory/constitution.md` (4.0.0), which the owner must approve.
**Input**: Give the answer and impact models read-only tools so they can look up more code before answering, instead of answering only from the first retrieved passages.

## User Scenarios & Testing

### User Story 1 - Ask questions that need more than the first passages (Priority: P1)

A signed-in user asks `/ask` a question whose answer spans several files. The model can search the index again, read a specific file, or both, then answers with citations to the passages it used.

**Acceptance Scenarios**:

1. **Given** an indexed repository and a question whose top retrieval score is at or above `RETRIEVAL_MIN_SCORE`, **When** the model calls `search_code` or `read_file`, **Then** the answer may cite passages from those results, and the citation shows the file path and line range.
2. **Given** a question whose top retrieval score is below `RETRIEVAL_MIN_SCORE`, **When** the request is made, **Then** the response is the fixed fallback and no model call (and no tool call) happens.
3. **Given** the model keeps requesting tools, **When** it reaches the round limit, **Then** tools are withheld and it must reply with the evidence it has.

### User Story 2 - Impact explanations can read the code they describe (Priority: P2)

A user runs `/impact <file path>`. The dependents list is the same as before. The plain-language explanation may call the tools to read the target or a dependent before explaining.

**Acceptance Scenarios**:

1. **Given** an indexed file with dependents, **When** impact runs, **Then** the response has the same dependents, depths, scope note, and `analysis_scope: file_level` as before.
2. **Given** the model is unavailable or overloaded, **When** impact runs, **Then** dependents are still returned with `explanation_unavailable_reason` set, as before.

### User Story 3 - Tools cannot reach other owners' data or change anything (Priority: P1)

**Acceptance Scenarios**:

1. **Given** the model passes an `owner_id` or `repo_id` in tool arguments, **When** a tool runs, **Then** the argument is ignored and the server's owner and repository are used.
2. **Given** the model asks to read a path that is not in the index (for example `../../etc/passwd`), **When** `read_file` runs, **Then** the result is `file_not_in_index`.
3. **Given** any tool call, **Then** no tool writes to the database or calls GitHub.

## Requirements

### Functional Requirements

- **FR-T1**: The model MAY call only `search_code`, `read_file`, `get_repo_overview`, and `list_dependents`. No other tool is declared.
- **FR-T2**: Every tool reads through `app/db/access.py` with the owner and repository set by the server when the request starts. Model-supplied identifiers MUST be ignored.
- **FR-T3**: Tools are read-only. They MUST NOT write, delete, or call GitHub or any network service other than the embedding provider used for `search_code`.
- **FR-T4**: `read_file` and `list_dependents` MUST return `file_not_in_index` for a path not in the owner's index for that repository.
- **FR-T5**: A request MUST make at most 4 tool-calling rounds and at most 4 tool calls per round. Later calls in a round get `call_limit_reached`. After the round limit, tools are withheld.
- **FR-T6**: A citation MUST refer to a passage the model received, either from the first retrieval or from a tool result in the same request. Other chunk indices are dropped, as before.
- **FR-T7**: Tool results are repository content. They MUST be wrapped in `<<<DATA>>>` delimiters and truncated to 6,000 characters.
- **FR-T8**: The fallback rule (FR-023), confidence rule, and two-malformed-replies-produce-503 rule are unchanged.
- **FR-T9**: Impact's dependents list, depths, scope note, and availability fields are unchanged. The explanation may use tools.
- **FR-T10**: No API request or response schema changes. `openapi.json` and `frontend/src/api/schema.gen.ts` do not change.

### Out of Scope

- Showing tool calls in the UI or logs. The question log records outcome and duration only.
- Function-level or call-graph analysis. Impact stays file-level.
- Tools that write, or that read GitHub at question time.
- Streaming answers.

### Open Questions

- Gemma's overload responses (HTTP 503) are retried by the existing backoff, which adds up to about 20 seconds per model call. With tools, a question can make up to 6 model calls, so the worst case is longer. The `/ask` p95 latency must be measured before MVP ship (constitution, Development Workflow).

## Success Criteria

- **SC-T1**: The owner-isolation and no-direct-SQL tests pass against a test database.
- **SC-T2**: Existing ask and impact API tests pass unchanged, except the two fake-client renames.
- **SC-T3**: A question that needs a second file is answered with citations from that file in a manual test (see the frontend test script in the plan).
- **SC-T4**: `/ask` p95 latency is measured with tools enabled and recorded before the MVP ships.
