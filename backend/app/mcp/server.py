"""FastMCP stdio server (T130). Run with `python -m app.mcp.server` (see .mcp.json).

Exposes ask_repo and analyze_impact only. Both delegate to the REST API through client.py.
"""

import sys

from mcp.server.fastmcp import FastMCP

from app.mcp import format as fmt
from app.mcp.client import RepoMindClient, ToolFailure


def make_server(client: RepoMindClient) -> FastMCP:
    mcp = FastMCP("repomind")

    @mcp.tool()
    async def ask_repo(question: str, repo_id: str) -> str:
        """Ask a question about an indexed repository. Returns the answer with citations."""
        return fmt.format_answer(await client.ask(repo_id, question))

    @mcp.tool()
    async def analyze_impact(file_path: str, repo_id: str) -> str:
        """List the files that depend on a file in an indexed repository (file level only)."""
        try:
            body = await client.impact(repo_id, file_path)
        except ToolFailure as exc:
            if exc.code == "file_not_in_index":
                return fmt.NOT_IN_INDEX
            raise
        return fmt.format_impact(body)

    return mcp


def main() -> None:
    try:
        client = RepoMindClient.from_env()
    except ToolFailure as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
    make_server(client).run(transport="stdio")


if __name__ == "__main__":
    main()
