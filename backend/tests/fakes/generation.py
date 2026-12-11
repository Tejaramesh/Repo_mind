"""Scripted fake GenerationClient (T045). Records every prompt and counts calls."""


class FakeGenerationClient:
    def __init__(self, responses: list[str] | None = None) -> None:
        self._responses = list(responses or [])
        self.calls: list[tuple[str, str]] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def script(self, *responses: str) -> None:
        self._responses.extend(responses)

    def generate(self, system_rules: str, user_content: str) -> str:
        self.calls.append((system_rules, user_content))
        if not self._responses:
            raise RuntimeError("FakeGenerationClient has no scripted response left")
        return self._responses.pop(0)
