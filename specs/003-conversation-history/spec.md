# Feature Specification: Saved Conversation History

**Status**: Draft for implementation · **Depends on**: specs/001-repomind-mvp, specs/002-agent-tools

## User Scenarios

### User Story 1: Keep questions and answers (Priority: P1)

A signed-in user asks questions about a repository. Each question and its answer are saved, so the
conversation is still there after a page refresh or a later visit.

**Acceptance Scenarios**:
1. **Given** a ready repository, **When** the user asks a question without a conversation ID, **Then** a
   new conversation is created, titled from the first 80 characters of the question, and the answer is saved.
2. **Given** an existing conversation, **When** the user asks with its ID, **Then** the new turn is appended
   to that conversation.
3. **Given** a question that gets the fallback answer, **When** it completes, **Then** the fallback is saved too.
4. **Given** a question that fails with `answer_unavailable` (503), **Then** nothing is saved.

### User Story 2: Reopen and delete past conversations (Priority: P1)

A user opens a list of earlier conversations for a repository, reopens one to see its turns, or deletes it.

**Acceptance Scenarios**:
1. **Given** saved conversations for repository R, **When** the user lists them, **Then** they appear newest
   first with title, last update, and turn count.
2. **Given** a conversation, **When** the user opens it, **Then** all its question and answer turns appear in order
   with their citations and confidence.
3. **Given** a conversation, **When** the user deletes it, **Then** it and its turns are removed and a follow-up
   request returns `conversation_not_found`.
4. **Given** a repository, **When** the user deletes the repository, **Then** all of its conversations are deleted too.

### User Story 3: Owners only (Priority: P1)

**Acceptance Scenarios**:
1. **Given** user A's conversation, **When** user B lists, opens, deletes it, or asks with its ID, **Then** the
   response is `conversation_not_found` (or `repo_not_available`), the same as for a missing ID.
2. **Given** a conversation ID for repository R1, **When** a question is asked against repository R2 with that ID,
   **Then** the request is refused with `conversation_not_found`.

## Requirements

- **FR-H1**: `POST /ask` accepts an optional `conversation_id`. The server creates a conversation when it is absent.
- **FR-H2**: A turn stores the question, the answer, the citations (file path, line range, excerpt), and the confidence (null for the fallback).
- **FR-H3**: `GET /repos/{repo_id}/conversations` lists the caller's conversations for that repository, newest first.
- **FR-H4**: `GET /conversations/{conversation_id}` returns the conversation and its turns in order.
- **FR-H5**: `DELETE /conversations/{conversation_id}` deletes one conversation and its turns (204).
- **FR-H6**: Deleting a repository deletes its conversations (cascade in the same transaction).
- **FR-H7**: All reads and writes go through `app/db/access.py`, with owner and repo filters and row-level security.
- **FR-H8**: The question text is never written to logs. Logs keep only the existing allowlisted fields.
- **FR-H9**: The retention notice says that saved conversations persist until the user deletes them.
- **FR-H10**: Impact results are not saved in this version.

## Out of Scope

- Impact analysis history.
- Renaming conversations, sharing them, or exporting them.
- Automatic expiry. Data stays until the user deletes it (decision recorded in the feature discussion).
- Storing conversations for an owner who has been removed.

## Success Criteria

- Owner-isolation tests for list, open, delete, and ask-with-ID pass.
- Repository deletion test shows zero conversations afterward.
- Frontend tests cover reopening a conversation and starting a new one.
