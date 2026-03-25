"""Per-IP rate limiting using a sliding window counter."""

import threading
import time
from dataclasses import dataclass, field


@dataclass
class RateLimitConfig:
    """Rate limiter configuration."""
    max_requests: int = 60
    window_seconds: float = 60.0


@dataclass
class _WindowEntry:
    timestamps: list[float] = field(default_factory=list)


class RateLimiter:
    """Thread-safe sliding window rate limiter keyed by IP address."""

    def __init__(self, config: RateLimitConfig | None = None):
        self._config = config or RateLimitConfig()
        self._lock = threading.Lock()
        self._windows: dict[str, _WindowEntry] = {}

    def is_allowed(self, ip: str) -> bool:
        """Check if a request from the given IP is allowed.

        Returns True if allowed, False if rate-limited.
        """
        now = time.time()
        cutoff = now - self._config.window_seconds

        with self._lock:
            entry = self._windows.get(ip)
            if entry is None:
                entry = _WindowEntry()
                self._windows[ip] = entry

            # Prune old timestamps
            entry.timestamps = [t for t in entry.timestamps if t > cutoff]

            if len(entry.timestamps) >= self._config.max_requests:
                return False

            entry.timestamps.append(now)
            return True

    def remaining(self, ip: str) -> int:
        """Return how many requests remain in the current window for this IP."""
        now = time.time()
        cutoff = now - self._config.window_seconds

        with self._lock:
            entry = self._windows.get(ip)
            if entry is None:
                return self._config.max_requests

            count = sum(1 for t in entry.timestamps if t > cutoff)
            return max(0, self._config.max_requests - count)

    def reset(self, ip: str) -> None:
        """Reset the rate limit window for an IP."""
        with self._lock:
            self._windows.pop(ip, None)

    def cleanup(self) -> int:
        """Remove stale entries. Returns number of entries cleaned."""
        now = time.time()
        cutoff = now - self._config.window_seconds
        removed = 0

        with self._lock:
            stale = [
                ip for ip, entry in self._windows.items()
                if not any(t > cutoff for t in entry.timestamps)
            ]
            for ip in stale:
                del self._windows[ip]
                removed += 1

        return removed
