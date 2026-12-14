# Implementation Plan: Read-Only Repository Tools for Ask and Impact

**Spec**: [spec.md](spec.md) | **Constitution**: 4.0.0 (Principle V amended; owner approval pending)

## Summary

`/ask` and `/impact` now run a bounded tool-calling loop. Gemma may call three read-only tools: `search_code`, `read_file`, and `list_dependents`. Each tool reads through the existing data-access module with the owner and repository fixed by the server. The loop is shared by ask and impact. The API shapes do not change.

## Constitution Check

| Principle | Status | How the design satisfies it |
|---|---|---|
| I. Owner Isolation | Satisfied, pending test run | Tools call only `access.py` functions, which add the owner and repo predicates. Model arguments are read only for query text and file paths. `RepoTools` is built per request from the principal. |
| II. Public Repositories Only | Not affected | No GitHub access is added. |
| III. Read-Only Access to Source Repositories | Not affected | No clone or source write path is changed. Tools read only indexed rows. |
| IV. Secrets Never Leak | Satisfied | Tool results come from indexed chunks, and secret-bearing files were already excluded at ingestion. Error payloads use fixed codes, not exception text. |
| V. Grounded, Cited, Scope-Honest Answers | Amended | The tool rule is redefined (4.0.0). Citations still map only to chunk indices the model received. The fallback, confidence, file-level scope, and 404 rules are unchanged. |
| VI. Atomic Indexing and User-Controlled Data | Not affected | Ingestion and publish are not changed. |

## Design

**Components** (all under `backend/app/`):

- `llm/generation.py`: the neutral types `ToolDecl`, `ToolCall`, `ToolReply`, `ModelTurn`, and the `generate_turn` protocol.
- `llm/gemma.py`: converts declarations to Gemma function declarations, sends tool results, and echoes the model's raw turn back unchanged. Retries provider overloads as before.
- `agent/loop.py`: `run_tool_loop`. Enforces the round cap (`MAX_TOOL_ROUNDS = 4`), the per-round call cap (`MAX_CALLS_PER_ROUND = 4`), and two malformed replies before `AnswerUnavailable`. Defines `AnswerUnavailable` and `MalformedReply`.
- `agent/tools.py`: `RepoTools` and `Evidence`. Evidence numbers the passages the model has seen, so citations can refer to them.
- `db/access.py`: adds `file_chunk_rows` (owner-scoped). No other table access is added.
- `retrieval/answer.py`, `services/qa_service.py`: the first retrieval is unchanged. Tools are bound to the same chunks, and citations resolve through the evidence registry.
- `impact/explain.py`, `services/impact_service.py`: the explanation uses the loop. Reason codes are unchanged, and an empty explanation still reports `model_error`.

**Decisions**:

- The first retrieval still gates the model call. Below the threshold, no model call and no tool call happen, as before.
- Confidence still comes from the first retrieval's top score. Tool results do not change it.
- Tool results are capped at 6,000 characters and `read_file` returns at most 6 chunks.
- `list_dependents` returns file paths, not passages. Citations still need a passage, so the model must use `read_file` or `search_code` to cite a dependent.
- Gemma function calling was verified with a live probe. The probe covered declaration, a function call, the echoed turn, the tool reply, and the final text.

**Risks**:

- Prompt injection through repository text. Mitigated by data delimiters, no write tools, and the server-fixed owner and repo. The existing injection tests cover the prompt; no new test covers injected text inside a tool result yet.
- Latency and cost: up to 6 model calls per question. The question rate limiter counts requests, not model calls.
- Overload: a 503 from Gemma during a tool round still ends the request with `answer_unavailable`.

## Testing Strategy

- **Non-database (run)**: `tests/unit/test_agent_tools.py`, `tests/unit/test_answer_rules.py`, `tests/unit/test_prompt_injection.py`, run through a standalone runner. All 20 pass. Lint passes.
- **Database-backed (not yet run)**: the full backend suite, the owner-isolation tests, `test_no_direct_sql`, and the ask and impact API tests. These need a test database; see Tasks.
- **Manual (frontend)**: the test script below.

## Frontend Test Script

Start the three processes from the project README:

```
cd backend && uv run --env-file ../.env uvicorn app.main:app --reload --port 8000
cd backend && uv run --env-file ../.env python -m app.jobs.worker
npm run --prefix frontend dev
```

Then, in the browser, sign in and index a public repository (any small public repository you choose).

**Commands and expected results**:

1. `/help` lists the three commands.
2. `/ask what does this project do?` shows an answer with at least one citation (file path and line range) and a confidence value.
3. `/ask what is the capital of France?` shows `I don't have enough information in this repo.` with no citations.
4. `/ask <question that needs two files>`, for example "where is the configuration loaded and where is it used?" Expect citations from more than one file. This is the main check that the tools are used.
5. `/impact <a file that exists in the index>` shows the dependents with depths, the file-level scope note, and an explanation (or a clear reason if the explanation is unavailable).
6. `/impact does/not/exist.py` shows the 404 message (`file_not_in_index`) and no dependents.
7. `/impact ../../etc/passwd` is refused by the client or returns the not-in-index message.
8. `hello` (no slash) shows the command-format error without a request.
9. Sign in as a second user (or use a second browser profile) and try `/ask` on the first user's repository. Expect `repo_not_available`.

**Questions to ask while testing** (each one should give a grounded, cited answer when the repository contains the answer):

- What does this project do?
- How is the database connection configured?
- Which file starts the application?
- What happens when indexing fails?
- Does any file call another file's function that is defined elsewhere? Which?

Also check that no answer contains a passage that isn't in the citation list, and that no answer claims function-level precision for impact.

**Known gap**: the UI does not show whether a tool was called. Question 4 is the best indirect check. Tool activity is not logged, so the backend log will not show it either.

## Tasks

- [x] T1. Verify Gemma function calling with a live probe (declaration, call, echoed turn, tool reply, final text).
- [x] T2. Add `ToolDecl`, `ToolCall`, `ToolReply`, `ModelTurn`, and `generate_turn` to `llm/generation.py`.
- [x] T3. Implement `generate_turn` in `llm/gemma.py`, with the existing retry behavior.
- [x] T4. Add `file_chunk_rows` to `db/access.py`.
- [x] T5. Implement `agent/loop.py` with round, call, and malformed limits.
- [x] T6. Implement `agent/tools.py`: `RepoTools`, `Evidence`, three tools, argument validation.
- [x] T7. Wire tools into `retrieval/answer.py` and `services/qa_service.py`.
- [x] T8. Wire tools into `impact/explain.py` and `services/impact_service.py`.
- [x] T9. Update the test fakes and the impact test fakes to `generate_turn`; rewrite the no-tools prompt test.
- [x] T10. Add `tests/unit/test_agent_tools.py`.
- [x] T11. Lint and format the changed files (the one remaining format issue, `app/ingestion/pipeline.py`, was already there).
- [x] T12. Update `docs/PRD.md`, `CLAUDE.md`, and the constitution (4.0.0, pending owner approval).
- [x] T13. Write this spec, plan, and task list.
- [ ] T14. Owner approves the constitution amendment before merge.
- [ ] T15. Provide a test database (separate from the app's database) and run the full backend suite, including owner isolation and `test_no_direct_sql`.
- [ ] T16. Run the frontend test script above and record the results.
- [ ] T17. Measure `/ask` p95 latency with tools enabled.
- [ ] T18. Add a test for an injected instruction inside a tool result.
