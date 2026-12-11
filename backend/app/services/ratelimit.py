import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    """In-process limiter: at most `limit` hits per `window` seconds per key.

    Fine for a single API process. With several replicas, move this to Redis (INCR + EXPIRE or a sorted set).
    """

    def __init__(self, window: float = 60.0) -> None:
        self.window = window
        self._hits: dict[object, deque[float]] = defaultdict(deque)

    def hit(self, key: object, limit: int) -> float | None:
        """Record a hit. Returns None if allowed, otherwise seconds until the next slot frees up."""
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if len(hits) >= limit:
            return self.window - (now - hits[0])
        hits.append(now)
        return None

    def reset(self) -> None:
        self._hits.clear()
