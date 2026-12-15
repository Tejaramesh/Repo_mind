# Tasks: Saved Conversation History

**Spec**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

## Backend

- [ ] T001 Migration `backend/app/db/migrations/versions/0008_conversations.py`: tables, indexes, RLS, grants.
- [ ] T002 `backend/app/db/models.py`: `conversations` and `conversation_turns` Core tables.
- [ ] T003 `backend/app/db/access.py`: conversation functions with `scope()` and owner filters.
- [ ] T004 `backend/app/services/conversation_service.py`: list, open, delete.
- [ ] T005 `backend/app/services/qa_service.py`: `conversation_id` check, save turn, return `conversation_id`.
- [ ] T006 `backend/app/api/routes/conversations.py` and `ask.py`: new routes and `AskBody.conversation_id`.
- [ ] T007 `backend/app/main.py`: register the conversations router.
- [ ] T008 `backend/tests/api/test_conversations.py`: save, append, fallback, 503 saves nothing, list, open, delete, repo-delete cascade.
- [ ] T009 `backend/tests/isolation/test_conversations.py`: owner isolation for every operation.
- [ ] T010 `backend/tests/unit/test_no_direct_sql.py`: add the two table names to the guard.
- [ ] T011 Regenerate `backend/openapi.json` and `frontend/src/api/schema.gen.ts`.

## Frontend

- [ ] T012 `frontend/src/api/types.ts`: conversation types, `conversation_id` on `AskResponse`.
- [ ] T013 `frontend/src/components/conversationEntries.ts`: pure mapping from stored turns to console entries.
- [ ] T014 `frontend/src/components/ConversationHistory.tsx`: list, open, new, delete.
- [ ] T015 `frontend/src/components/CommandConsole.tsx`: History button, active conversation, sends `conversation_id`.
- [ ] T016 `frontend/src/components/RetentionNotice.tsx` and its test: state that saved conversations persist until deleted.
- [ ] T017 Tests: `conversationEntries.test.ts`, `ConversationHistory.test.tsx`.

## Docs

- [ ] T018 `README.md`: retention line and API overview list the new endpoints.

## Verification (needs a test database, see README "Tests and lint")

- [ ] T019 Backend: `ruff check`, then the full pytest suite.
- [ ] T020 Frontend: `typecheck`, `test`, `build`, and `gen:check`.
