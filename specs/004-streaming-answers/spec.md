# Feature Specification: Streaming Answers

**Status**: Draft, not yet approved · **Depends on**: specs/001-repomind-mvp, specs/002-agent-tools, specs/003-conversation-history

## User Scenarios

### User Story 1: See sources and progress while the answer is prepared (Priority: P1)

A signed-in user asks a question. Instead of a blank wait, the console shows the matching sources as soon as
retrieval finishes, and a short status line while the model looks up more code.

**Acceptance Scenarios**:
1. **Given** a ready repository and a question that passes the relevance gate, **When** the answer cites a passage,
   **Then** that source (file path and line range) appears. Sources are never shown for a fallback answer.
2. **Given** the model requests a tool, **When** the tool round runs, **Then** the console shows a status line
   naming the kind of lookup (for example "Searching code" or "Reading a file"), not the tool's raw output.
3. **Given** the question fails after sources were shown (for example `answer_unavailable`), **Then** the console
   shows the error in place of the answer, and nothing is saved to the conversation.
4. **Given** the question is below the relevance gate, **When** it is asked, **Then** the fallback answer appears
   and no status line is shown for model calls, because no model call is made.

### User Story 2: Read the answer as it is written (Priority: P2, format decided in D1)

The answer text appears word by word while the model writes it, instead of all at once.

**Acceptance Scenarios**:
1. **Given** a question that gets an answer, **When** the model writes it, **Then** the text appears progressively
   in the console.
2. **Given** the answer's citations are rejected by the server after the text was streamed, **Then** the console
   replaces the text with the fallback answer, and the saved turn holds the fallback (not the streamed text).
3. **Given** the model's reply is malformed twice, **Then** the console shows the 503 error and nothing is saved.

### User Story 3: API clients keep the current contract (Priority: P1)

**Acceptance Scenarios**:
1. **Given** an API client that calls `POST /ask` as before, **When** it asks a question, **Then** it receives the
   same single JSON response as today (answer, citations, confidence, conversation_id).
2. **Given** a streaming request, **When** it completes, **Then** the saved conversation turn and the logged outcome
   match what the JSON endpoint would have produced for the same question.

## Requirements

- **FR-S1**: A source (file path, line range, and a short excerpt) is sent to the client when the streamed answer
  first cites it with a valid `[n]` marker. A reset withdraws the sources sent for the discarded text. A fallback
  answer sends no sources.
- **FR-S2**: While tool rounds run, the server sends status events that name only the kind of lookup. Tool
  arguments and results are not sent as status.
- **FR-S3**: A streaming request carries the same `Authorization` header as today. No credential or owner ID is put
  in the URL or the response body.
- **FR-S4**: The existing `POST /ask` JSON endpoint keeps its current request and response shape. The streaming
  behaviour is an addition, not a replacement.
- **FR-S5**: The same rules apply as today: the relevance gate, the citation checks, confidence from the top score,
  the fallback, and the 503 after two malformed replies.
- **FR-S6**: A conversation turn is saved only after the answer completes and validates. A failed or
  replaced answer is not saved as streamed.
- **FR-S7**: The rate limit counts one question per request, whether or not the answer streams.
- **FR-S8**: Logs keep only the existing allowlisted fields. Question text, answer text, and tool output are not
  logged (FR-013 and the logging rules).
- **FR-S9** (P2 only): The answer format shown during streaming follows the outcome of decision D1.

## Decisions

- **D1. Answer format for streaming. Decided: inline citations.** The model streams plain text and puts each
  passage number in square brackets after the statement it supports, for example `[3]`. The server checks each
  number against the passages the model was shown and removes unknown ones. The final `done` event carries the
  checked answer, which replaces the streamed text. A reply with no valid citation becomes the fallback (after a
  `reset`). The JSON route keeps its own prompt and format. Options considered: citations in a final event after the
  text (rejected, citations are checked only at the end); keep JSON and parse it while streaming (rejected, fragile).
- **D2. Transport. Adopted as the default.** Server-sent events over a `POST`, read with `fetch` streaming, since
  `EventSource` cannot send an `Authorization` header. Used unless the owner changes it.

## Out of Scope

- Streaming for `/impact`. Impact explanations stay as they are in this feature.
- Streaming for the repository list, job status, or conversation endpoints.
- Changing the retrieval method, thresholds, or citation rules.
- Client-side caching of streamed answers.

## Success Criteria

- **SC-S1**: In a manual check on a ready repository, every source shown is cited by the final answer, and no
  source appears for an out-of-scope question.
- **SC-S2**: API clients calling `POST /ask` see no change in response shape, status codes, or error codes.
- **SC-S3**: No question text, answer text, or tool output appears in the logs after the change (checked by the
  existing logging allowlist test, extended to the stream).
