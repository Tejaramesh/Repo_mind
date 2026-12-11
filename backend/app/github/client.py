"""Visibility checker interface (T042). The httpx implementation comes in US2 (T084)."""

from enum import Enum
from typing import Protocol


class Visibility(Enum):
    PUBLIC = "public"
    NOT_PUBLIC = "not_public"
    UNAVAILABLE = "unavailable"


class VisibilityChecker(Protocol):
    def check(self, owner: str, name: str) -> Visibility:
        """Unauthenticated visibility check. Never sends credentials (constitution II)."""
        ...
