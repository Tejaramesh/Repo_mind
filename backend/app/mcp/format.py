"""Text shapes for MCP tool results (T129). Exactly as in contracts/mcp-tools.md."""

from typing import Any

FALLBACK = "I don't have enough information in this repo."
NOT_IN_INDEX = "This file is not in the index."
SCOPE_LINE = (
    "Impact analysis for {path} (file-level only: this does not assess individual "
    "functions or call graphs)."
)
EXPLANATION_UNAVAILABLE = "Explanation unavailable; dependents listed above."
EXCERPT_LIMIT = 160


def _excerpt(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= EXCERPT_LIMIT else flat[: EXCERPT_LIMIT - 1] + "…"


def format_answer(body: dict[str, Any]) -> str:
    citations = body.get("citations") or []
    if not citations:
        # The fallback answer is the exact fallback text, with no citations or confidence line.
        return body["answer"] if body.get("answer") else FALLBACK
    lines = [body["answer"], "", "Citations:"]
    for c in citations:
        lines.append(
            f'- {c["file_path"]}:{c["start_line"]}-{c["end_line"]} — "{_excerpt(c["excerpt"])}"'
        )
    lines += ["", f"Confidence: {body['confidence']}"]
    return "\n".join(lines)


def format_impact(body: dict[str, Any]) -> str:
    if body.get("dependency_info") != "available":
        return body["message"]
    lines = [SCOPE_LINE.format(path=body["file_path"]), "", "Dependents:"]
    dependents = body.get("dependents") or []
    if not dependents:
        lines.append("- none")
    for d in dependents:
        lines.append(f"- depth {d['depth']}: {d['file_path']}")
    explanation = body.get("explanation") or EXPLANATION_UNAVAILABLE
    lines += ["", "Explanation:", explanation]
    return "\n".join(lines)
