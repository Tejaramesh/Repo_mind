# RepoMind

RepoMind answers cited questions about a public GitHub repository and shows file-level impact analysis.
Only public repositories are accepted. Indexed data persists until you delete it.

## Pinned models

- Generation: `gemma-4-26b-a4b-it` (Google AI Studio)
- Embeddings: `gemini-embedding-001` at 1,024 dimensions, Gemini API free tier (replaces `voyage-code-3`; no indexed data existed before the change)

A test fails if the configured generation model differs from the ID above.

## Environment variables (names only)

Set these in your local environment or the hosting platform. Never commit values.

- `DATABASE_URL` (application role `repomind_app`), `DATABASE_OWNER_URL` (migrations only)
- `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`
- `SESSION_SIGNING_KEY`, `LOG_HASH_KEY`
- `VOYAGE_API_KEY`, `GOOGLE_API_KEY`
- `FRONTEND_ORIGIN`, `FRONTEND_PREVIEW_PROJECT`
- `RETRIEVAL_MIN_SCORE`, `RETRIEVAL_HIGH_SCORE` (required in production)
- `VITE_API_BASE_URL` (frontend build)
- `REPOMIND_API_BASE_URL` (MCP adapter; default `http://localhost:8000`), `REPOMIND_API_TOKEN` (optional MCP override), `REPOMIND_CREDENTIALS_FILE` (optional)

The MCP adapter signs in through the browser on its first tool call and stores its own token in
`~/.config/repomind/credentials.json` (owner-only). Set `REPOMIND_API_TOKEN` only to use a token you created yourself.

## GitHub App sign-in

Create a GitHub App for sign-in only. Grant **no repository permissions**. The sign-in flow requests no scope and
RepoMind does not keep the GitHub user token.

## Local development

    docker compose up -d db
    uv sync --project backend
    uv run --project backend pytest backend/tests

## Data retention

Indexed repository content and its embeddings are stored until you delete them with the delete action.
Deleting removes RepoMind's stored data only. The GitHub repository is not changed.
