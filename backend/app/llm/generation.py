"""Generation client interface (T041, interface part only).

The google-genai implementation waits for spike S3 (T018), which confirms system-instruction support
and JSON reliability for gemma-4-26b-a4b-it. Until S3 runs, only this Protocol exists.
"""

from typing import Protocol


class GenerationClient(Protocol):
    def generate(self, system_rules: str, user_content: str) -> str:
        """Return the model's text for one request. No tools are configured (constitution V)."""
        ...
