# Implementation Plan: Streaming Answers (spec 004)

**Decisions used**: D1 = option (b), plain-text answer streamed, citations in a final event. D2 = server-sent events
over `POST`, read with `fetch` streaming (adopted default).

## Approach

Add a new streaming route beside `POST /ask`. The JSON route stays as it is (FR-S4). Both routes share the same
retrieval, gate, tool loop, and citation checks. Only the delivery differs.

### Stream events (server to client)

Each event is one SSE frame with a JSON payload. Event names:

- `sources`: retrieved passages (file path, line range, excerpt). Sent right after retrieval.
- `status`: a label for a tool round, such as `searching_code` or `reading_file`. No arguments, no results.
- `text`: a piece of answer text.
- `reset`: discard the text streamed so far (used when a malformed reply is retried).
- `citations`: the validated citations, sent after the answer ends.
- `done`: the final answer, confidence, and `conversation_id`. The turn has been saved.
- `error`: a fixed reason code (for example `answer_unavailable`). Nothing is saved.

### Model output contract (D1, inline citations)

The streaming route uses its own prompt (`STREAM_RULES` in `app/retrieval/stream_answer.py`). The model writes
plain text and puts each passage number in square brackets after the statement it supports, for example `[3]`.
The server:

1. Streams text to the client as it arrives (`text` events).
2. Checks each `[n]` against the passages the model saw (retrieved or read through a tool). Unknown numbers are removed
   from the final text. Valid numbers become citations, listed once in order of first use.
3. If no valid citation remains, sends `reset` and the fallback, and saves the fallback.
4. Sends `done` with the checked answer. The client replaces the streamed text with it.

The JSON route (`POST /ask`) is unchanged and keeps its JSON prompt and parser.

### Backend changes

- `app/llm/openrouter_generation.py`: add a streaming method that posts with `stream: true` and yields text deltas.
  Tool-call deltas are collected into a `ModelTurn`, the same shape the loop uses today.
- `app/agent/loop.py`: a streaming variant of `run_tool_loop` that yields events. Tool rounds emit `status`.
  Text from the final turn is passed through the marker splitter. Malformed-reply handling emits `reset` before
  the retry. The 2-round and 45-second limits stay as they are.
- `app/retrieval/answer.py`: the prompt asks for plain text plus the marker line. The JSON parser remains for the
  JSON route until that route is retired, which is out of scope here.
- `app/services/qa_service.py`: a generator that runs retrieval and the gate, emits `sources`, runs the streaming
  loop, saves the turn only after validation, and emits `done` or `error`. The rate limit is checked once before
  the stream starts (FR-S7).
- `app/api/routes/ask.py`: `POST /ask/stream` returns `text/event-stream`. Auth uses the same `Authorization`
  dependency (FR-S3).
- Logging: only the existing allowlisted fields. No question, answer, or tool text (FR-S8).

### Frontend changes

- `frontend/src/api/client.ts`: a streaming helper that calls `fetch` with the bearer header, reads
  `response.body` through a reader, splits SSE frames, and calls a handler per event. Components still do not call
  `fetch` directly; the helper lives in the client module.
- `frontend/src/components/CommandConsole.tsx`: for `/ask`, use the streaming helper. Show sources as soon as they
  arrive, a status line during tool rounds, and the answer text as it grows. On `reset`, clear the answer text.
  On `error`, show the error in place of the answer.
- `frontend/src/api/types.ts`: typed event payloads.

### Testing

- Fake generation client that yields scripted deltas, tool calls, and malformed replies (no network).
- Splitter tests: marker split across deltas, marker absent, invalid JSON after marker.
- Event order tests: `sources` before `text`; `status` only during tool rounds; `done` last on success.
- Failure tests: 503 path emits `error` and saves nothing; fallback path emits `reset` then the fallback text.
- JSON route regression: `POST /ask` response shape unchanged.
- Logging allowlist test extended to the stream.
- Isolation: the stream route uses the same owner checks; a conversation ID from another owner is refused.
- Frontend: SSE parser tests, and console tests for sources-before-text and reset behaviour.

### Order of work

1. Splitter and streaming generation client (no route yet), with tests.
2. Streaming loop and `qa_service` generator, with tests.
3. `POST /ask/stream` route and auth tests.
4. Frontend helper and console rendering, with tests.
5. Regression runs: backend and frontend suites, lint, typecheck, OpenAPI regeneration.

## Risks

- **Model compliance:** the model may omit or misplace the marker. The fallback handles that, but the rate of
  fallbacks may rise. Measure it with the manual question set before release.
- **Reset in the UI:** a reset after visible text is the least pleasant case. It should be rare after the first
  attempt; if it is not, revisit the contract.
- **Streaming with tools:** tool-call deltas arrive in pieces. They must be assembled before a tool runs.
- **Proxies and buffering:** some hosts buffer responses. The local dev setup should be checked first.
