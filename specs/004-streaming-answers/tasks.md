# Tasks: Streaming Answers (spec 004)

Format: `[ID] [P?] [Story] Description`. `[P]` means it can run in parallel with other `[P]` tasks in the same phase.
Stories: US1 = sources and status, US2 = answer text streaming, US3 = API contract unchanged.

## Phase 1: Setup

- [ ] T001 Confirm the baseline: backend and frontend suites pass on branch `test` before any change. Record the counts.
- [ ] T002 Add the event names and payload types to `frontend/src/api/types.ts` (sources, status, text, reset, citations, done, error).

## Phase 2: Foundation

- [ ] T003 [P] Write the marker splitter in `backend/app/retrieval/stream_split.py`: holds back partial markers, emits text before `<<<CITATIONS>>>`, and returns the parsed citation list.
- [ ] T004 [P] Tests for the splitter: marker split across deltas, no marker, invalid JSON after the marker, unknown indices.
- [ ] T005 Add a streaming method to `backend/app/llm/openrouter_generation.py` (`stream: true`), yielding text deltas and returning a `ModelTurn` with assembled tool calls.
- [ ] T006 Tests for the streaming client with a fake HTTP stream: text deltas, tool-call deltas, HTTP error mapped to `AnswerUnavailable`.

## Phase 3: US1 — Sources and status (P1)

- [ ] T007 [US1] Add a streaming variant of the tool loop in `backend/app/agent/loop.py` that yields `status` events per tool round and keeps the existing round and time limits.
- [ ] T008 [US1] Add the streaming generator to `backend/app/services/qa_service.py`: retrieval, gate, then `sources`, then the loop, then `done` or `error`. Save only after validation.
- [ ] T009 [US1] Add `POST /ask/stream` in `backend/app/api/routes/ask.py` returning `text/event-stream`, using the same auth dependency and the rate limit check (once per request).
- [ ] T010 [US1] Backend tests: `sources` arrives before any `text`; `status` appears only during tool rounds; a gated question emits no `status` and returns the fallback.
- [ ] T011 [US1] Backend tests: failure after `sources` emits `error`, saves nothing, and does not leak exception text.
- [ ] T012 [US1] Frontend: add the SSE streaming helper to `frontend/src/api/client.ts` (fetch with bearer header, reader, frame splitting). Unit-test the frame parser.
- [ ] T013 [US1] Frontend: render `sources` immediately and `status` lines in `frontend/src/components/CommandConsole.tsx`. Console test: sources appear before answer text.

## Phase 4: US2 — Answer text streaming (P2, format from D1)

- [ ] T014 [US2] Update the answer prompt in `backend/app/retrieval/answer.py` to request plain text followed by `<<<CITATIONS>>>` and a JSON index array. Keep the JSON parser for the existing route.
- [ ] T015 [US2] Wire the splitter into the streaming loop so `text` events stop at the marker and `citations` is sent after the stream ends.
- [ ] T016 [US2] Implement `reset` on a malformed reply followed by a retry, and the fallback path (`reset` then fallback text, saved as fallback).
- [ ] T017 [US2] Backend tests: marker never reaches a `text` event; fallback replaces streamed text via `reset`; two malformed replies emit `error` (503 reason) and save nothing.
- [ ] T018 [US2] Frontend: append `text` events to the answer, clear on `reset`, show `citations` and confidence on `done`. Console tests for growing text and reset.

## Phase 5: US3 — API contract unchanged (P1)

- [ ] T019 [US3] Regression tests: `POST /ask` response shape, status codes, and error codes unchanged (existing `test_ask*.py` must pass without edits).
- [ ] T020 [US3] Check that a streamed turn is saved and logged with the same fields as the JSON route for the same question.
- [ ] T021 [US3] Extend the logging allowlist test to cover the stream (no question, answer, or tool text in logs).
- [ ] T022 [US3] Isolation test: a conversation ID from another owner, or from another repo, is refused on the stream route.

## Phase 6: Polish

- [ ] T023 Regenerate `backend/openapi.json` and `frontend/src/api/schema.gen.ts` if the route schema changed (`npm run --prefix frontend gen`). Do not hand-edit the generated file.
- [ ] T024 Run `ruff check`, `ruff format --check` (expect the same 2 pre-existing files), `npm run --prefix frontend typecheck`, and both test suites.
- [ ] T025 Manual check on a ready repository: sources appear first, status lines show during tool use, text streams, citations and confidence appear at the end. Record the fallback rate on the manual question set.
- [ ] T026 Update `CLAUDE.md` (Question answering section) and `README.md` (API overview) for the stream route and the output contract, once merged.
