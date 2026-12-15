# Implementation Plan: Saved Conversation History

**Spec**: [spec.md](spec.md)

## Summary

Add two owner-scoped tables, `conversations` and `conversation_turns`, saved by `/ask`. Add list, open,
and delete endpoints. The console gets a History panel that loads only when opened. Repository deletion
removes conversations through the existing foreign-key cascade.

## Constitution Check

| Principle | Status | How it is satisfied |
|---|---|---|
| I. Owner Isolation | Satisfied | Both tables carry `owner_id` and have row-level security. Every query goes through `access.py` with `scope()`. `owner_id` comes only from the principal. |
| II. Public Repos Only | Not affected | No GitHub access is added. |
| III. Read-Only Source | Not affected | No write to any repository. |
| IV. Secrets Never Leak | Satisfied | Stored excerpts come from indexed chunks, and secret files were already excluded at ingestion. Question text is not logged (FR-H8). |
| V. Grounded Answers | Satisfied | Saved citations are the ones the server produced. The fallback and confidence rules are unchanged. |
| VI. User-Controlled Data | Satisfied | Deleting a repo cascades to conversations. Conversations can be deleted one at a time. The retention notice is updated (FR-H9). |

## Design

**Migration `0008_conversations`** (down-revision `0007_global_tables_rls_off`):
- `conversations`: `id` uuid pk, `owner_id` text, `repo_id` uuid FK to `repositories.id` ON DELETE CASCADE, `title` text, `created_at`, `updated_at`. Index on `(owner_id, repo_id, updated_at)`.
- `conversation_turns`: `id` uuid pk, `owner_id` text, `conversation_id` uuid FK ON DELETE CASCADE, `question` text, `answer` text, `citations` jsonb, `confidence` text null, `created_at`. Index on `(owner_id, conversation_id, created_at)`.
- RLS enabled on both, with the same `owner_isolation` policy as migration 0002. Explicit `GRANT SELECT, INSERT, UPDATE, DELETE` to `repomind_app`.
- `OWNER_SCOPED_TABLES` in `models.py` is left unchanged, because migration 0002 imports it and would then fail on a fresh database.

**`app/db/access.py`** (new functions):
- `conversation_exists(owner_id, repo_id, conversation_id)`
- `create_conversation(owner_id, repo_id, title)`
- `save_turn(owner_id, repo_id, conversation_id, question, answer, citations, confidence)`: checks that the conversation belongs to the owner and repo, inserts the turn, and bumps `updated_at`. Returns False when the conversation is not found.
- `list_conversations(owner_id, repo_id)`
- `get_conversation(owner_id, conversation_id)`: conversation plus turns.
- `delete_conversation(owner_id, conversation_id)`

**`app/services/conversation_service.py`**: list, open, and delete, with the same error codes for foreign and missing IDs.

**`app/services/qa_service.py`**: an optional `conversation_id` is checked before the rate limit and retrieval, so a bad ID costs no model call. The turn is saved after a successful answer, fallback included. A 503 saves nothing.

**Routes**: `app/api/routes/conversations.py` with `GET /repos/{repo_id}/conversations`, `GET /conversations/{conversation_id}`, and `DELETE /conversations/{conversation_id}`. `AskBody` gains `conversation_id`. The `/ask` response gains `conversation_id`.

**Frontend**: `ConversationHistory.tsx` is mounted only when the History panel is open, so it fetches only then. `CommandConsole` gets an active conversation ID. Its mapping from stored turns to console entries is a pure function, tested separately. `RetentionNotice` text is updated.

**Tests**: `tests/api/test_conversations.py` (save, append, fallback, 503, list, open, delete, cascade on repo delete, ID from another repo), `tests/isolation/test_conversations.py` (cross-owner list, open, delete, ask-with-ID), and the guard in `tests/unit/test_no_direct_sql.py` now includes the new table names. Frontend: `conversationEntries.test.ts`, `ConversationHistory.test.tsx`, and an updated `RetentionNotice.test.tsx`.

## Risks

- Cascade deletes and RLS: whether referential-integrity cascades bypass RLS. The repo-deletion test checks this directly.
- Retention: conversations persist until deleted, the same promise as indexed data. The notice now says so.
