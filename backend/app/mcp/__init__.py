"""MCP stdio adapter (US7). Calls the REST API with a personal access token.

This package must not import retrieval, ingestion, or database code, and must not read model or
database key variables (constitution, MCP bullet; tests/mcp/test_adapter.py enforces this).
"""
