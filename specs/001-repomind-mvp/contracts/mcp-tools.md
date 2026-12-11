# MCP Tool Contract: RepoMind

**Feature**: [spec.md](../spec.md) · **Plan**: [plan.md](../plan.md) · **REST contract**: [rest-api.md](rest-api.md)

The MCP server is a stdio adapter (FR-27). It runs on the developer's machine, calls the REST API with the user's personal access token, and holds no model or database keys. It adds no retrieval logic. This pattern is permitted by constitution 1.1.0 (MCP bullet) and PRD FR-30 as amended.

---

## Server

- **Framework**: official `mcp` Python SDK, FastMCP interface, stdio transport.
- **Entry**: `backend/app/mcp/server.py`, run by Claude Code through `.mcp.json`.
- **Configuration** (environment only, never committed):

| Variable | Purpose |
|----------|---------|
| `REPOMIND_API_BASE_URL` | Backend base URL, for example the Railway service URL |
| `REPOMIND_API_TOKEN` | Personal access token (`rmpat_…`), created in the web app |

`.mcp.json` contains only references to these names:

```json
{
  "mcpServers": {
    "repomind": {
      "command": "uv",
      "args": ["run", "--project", "backend", "python", "-m", "app.mcp.server"],
      "env": {
        "REPOMIND_API_BASE_URL": "${REPOMIND_API_BASE_URL}",
        "REPOMIND_API_TOKEN": "${REPOMIND_API_TOKEN}"
      }
    }
  }
}
```

Spike S5 confirms variable expansion in `.mcp.json`.

- The server sends `Authorization: Bearer $REPOMIND_API_TOKEN` on every call.
- A missing or revoked token produces a tool error with the REST `error` code and the same wording the web app shows. The token value is never echoed.

---

## Tool: `ask_repo`

Maps to `POST /ask` (FR-028 in the PRD).

**Parameters**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `question` | string | yes | 1–1000 characters |
| `repo_id` | string (uuid) | yes | An indexed repository the token owner can see |

**Result** (text content; the answer is identical to the web app's):

```text
<answer text>

Citations:
- app/auth.py:12-40 — "short excerpt"
- app/routes.py:3-18 — "short excerpt"

Confidence: high
```

Fallback result, exact text:

```text
I don't have enough information in this repo.
```

**Tool errors** (returned as MCP tool errors, not exceptions):

| REST code | Tool message |
|-----------|--------------|
| `unauthenticated` | Token missing, invalid, or revoked. Create a new token in the RepoMind web app. |
| `repo_not_available` | This repository is not available to you. |
| `repo_not_ready` | Indexing is not finished (status: `<status>`). |
| `rate_limited` | Too many questions. Wait `<Retry-After>` seconds. |
| `answer_unavailable` | RepoMind could not produce an answer. Try again. |

---

## Tool: `analyze_impact`

Maps to `POST /impact`.

**Parameters**

| Name | Type | Required | Notes |
|------|------|----------|-------|
| `file_path` | string | yes | Repository-relative path |
| `repo_id` | string (uuid) | yes | An indexed repository the token owner can see |

**Result** (text content):

```text
Impact analysis for app/auth.py (file-level only: this does not assess individual functions or call graphs).

Dependents:
- depth 1: app/routes.py
- depth 2: app/main.py

Explanation:
<explanation text, or "Explanation unavailable; dependents listed above.">
```

When dependency information is not available for the file type:

```text
Dependency information is not available for this file type (.md). No dependents are reported.
```

Not in the index:

```text
This file is not in the index.
```

**Tool errors**: same mapping as `ask_repo`, plus `file_not_in_index` handled as the result text above rather than as an error.

---

## Parity with the web app (SC-011, FR-042)

- Both tools call the same REST routes the web app calls. The same answer, citations, and fallback text come back for the same question.
- Both tools inherit every ownership rule. A token can only reach its owner's repositories, and foreign IDs return the same `repo_not_available` the web app returns.
- Indexing is not exposed through MCP in this version. The spec requires only `ask_repo` and `analyze_impact`.
- Repository content returned to the agent is source material only. The tools do not execute anything from it (constitution V).
