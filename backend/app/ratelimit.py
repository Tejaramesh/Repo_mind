"""Per-owner sliding-window limiter for questions (T074, FR-027: 20 per minute)."""

import math
import time
from collections import defaultdict, deque

from app.config import QUESTIONS_PER_MINUTE


class SlidingWindowLimiter:
    def __init__(
        self, limit: int = QUESTIONS_PER_MINUTE, window_seconds: float = 60.0, clock=time.monotonic
    ):
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds). A refused call is not recorded."""
        now = self._clock()
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            retry = math.ceil(self.window - (now - hits[0]))
            return False, max(retry, 1)
        hits.append(now)
        return True, 0

    def reset(self) -> None:
        self._hits.clear()


question_limiter = SlidingWindowLimiter()
