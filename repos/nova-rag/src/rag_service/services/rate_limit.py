"""
A small in-process rate limiter (sliding window, per key).

Deliberately dependency-free: no Redis round-trip, no extra middleware stack.
Good enough for a single-instance deployment; for multi-instance setups put a
real API gateway in front (or swap this for a Redis-backed limiter).
"""

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional, Tuple

from ..config import get_settings
from ..logging_config import get_logger

logger = get_logger(__name__)

_lock = threading.Lock()
_windows: Dict[str, Deque[float]] = defaultdict(deque)


def check_rate_limit(key: str) -> Tuple[bool, Optional[int]]:
    """
    Return ``(allowed, retry_after_seconds)`` for ``key``.

    ``retry_after_seconds`` is None when the request is allowed.
    """
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return True, None

    limit = max(1, settings.rate_limit_requests)
    window = max(1, settings.rate_limit_window)
    now = time.time()

    with _lock:
        bucket = _windows[key]
        while bucket and now - bucket[0] >= window:
            bucket.popleft()

        if len(bucket) >= limit:
            retry_after = int(window - (now - bucket[0])) + 1
            return False, retry_after

        bucket.append(now)

        # Opportunistic cleanup so the dict does not grow forever
        if len(_windows) > 10000:
            for stale_key in [k for k, v in _windows.items() if not v]:
                _windows.pop(stale_key, None)

    return True, None


def reset() -> None:
    """Clear all windows (used by tests)."""
    with _lock:
        _windows.clear()
