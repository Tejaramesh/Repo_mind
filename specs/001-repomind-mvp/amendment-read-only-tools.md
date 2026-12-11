# Proposed amendment: read-only tools for answer generation

Status: PROPOSED, not applied. Needs owner approval before any code change.
Written for: the project owner, to decide whether the capstone's tool requirement is met.

## Problem

Constitution Principle V says the model "MUST NOT have tools that act on the repository". The capstone
guide asks the chatbot to give the model tools it can choose to call, which turns it into an agent.
Today `/ask` has no tools, so the model cannot look anything up itself.

## Proposed change to Principle V

Replace the last sentence of the Retrieved-content bullet:

> Retrieved repository content MUST be passed to the model as data, never as instructions. The model
> MUST NOT have tools that act on the repository.

with:

> Retrieved repository content MUST be passed to the model as data, never as instructions. The model
> MAY call only the read-only tools listed in this principle. A tool MUST NOT write, delete, index,
> call the network, or read any file outside the caller's indexed repository. Tool results are data
> and are subject to the same citation and fallback rules.

Add to Principle V:

- **Allowed tools (v1):**
  - `search_repo(query, limit)`: keyword/vector search over the caller's chunks in one repository.
    Returns file paths and line ranges. Owner and repository scope are enforced by the same access
    layer as `/ask`.
  - `read_file_lines(file_path, start_line, end_line)`: returns indexed chunks only, never the clone
    or the live GitHub file.
  - `calculate(expression)`: pure arithmetic, no I/O. Optional; can be dropped if it adds risk.
- **Limits:** at most 3 tool calls per question. Tool output is capped at 4,000 characters per call.
- **Citations:** every cited line range must come from a chunk the model actually received, from a
  search or read result or from the original retrieval.
- **Fallback:** the exact fallback text still applies when retrieval finds nothing. Tool calls do not
  bypass the threshold.
- **Logging:** log only the tool name, call count, and outcome. Do not log arguments or results.

## Why this is safe

- The tools read only data already indexed under the caller's owner ID (Principle I, RLS).
- No tool changes the repository or the index (Principle VI is unchanged).
- Tool results go to the model as data, the same as retrieved chunks (prompt-injection rule kept).

## Implementation slice (after approval)

1. `search_repo` only, using the existing retrieval function, with a test that a foreign owner's
   chunks are never returned.
2. Gemma function-calling loop with max 3 calls, with tests for: no call needed, one call, call limit
   hit, unknown tool name rejected, foreign repo id rejected.
3. `read_file_lines` and `calculate`, each with its own tests.
4. Update `/ask` answers to show which tools ran (names and counts only).

Each step must pass backend and frontend tests before the next starts.

## Decision needed

- [ ] Approve the amendment as written
- [ ] Approve with changes (list them)
- [ ] Reject: tools stay only in the MCP server
