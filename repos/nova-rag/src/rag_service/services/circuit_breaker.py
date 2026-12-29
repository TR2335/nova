"""
A minimal, dependency-free circuit breaker for outbound model calls.

States: closed -> open -> half-open -> closed.

Usage::

    breaker = get_breaker("rerank")
    if breaker.allow():
        try:
            ...
            breaker.record_success()
        except Exception:
            breaker.record_failure()
            raise
    else:
        # fast-fail / degrade
        ...
"""

import threading
import time
from typing import Dict, Optional

from ..config import get_settings
from ..logging_config import get_logger

logger = get_logger(__name__)


class CircuitBreaker:
    """Thread-safe circuit breaker."""

    def __init__(self, name: str, failure_threshold: int, recovery_timeout: int) -> None:
        self.name = name
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout = max(1, recovery_timeout)

        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at: Optional[float] = None
        self._half_open = False

    @property
    def state(self) -> str:
        if self._opened_at is None:
            return "closed"
        if time.time() - self._opened_at >= self.recovery_timeout:
            return "half-open"
        return "open"

    def allow(self) -> bool:
        """Return True when a call may proceed."""
        settings = get_settings()
        if not settings.circuit_breaker_enabled:
            return True

        with self._lock:
            if self._opened_at is None:
                return True
            if time.time() - self._opened_at >= self.recovery_timeout:
                # Allow a single probe request
                self._half_open = True
                self._opened_at = time.time()
                logger.info("Circuit breaker half-open, allowing probe", breaker=self.name)
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            if self._failures or self._opened_at is not None:
                logger.info("Circuit breaker closed", breaker=self.name)
            self._failures = 0
            self._opened_at = None
            self._half_open = False

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._half_open or self._failures >= self.failure_threshold:
                if self._opened_at is None:
                    logger.warning(
                        "Circuit breaker opened",
                        breaker=self.name,
                        failures=self._failures,
                    )
                self._opened_at = time.time()
                self._half_open = False

    def snapshot(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "state": self.state,
            "failures": self._failures,
            "opened_at": self._opened_at,
        }


_breakers: Dict[str, CircuitBreaker] = {}
_breakers_lock = threading.Lock()


def get_breaker(name: str) -> CircuitBreaker:
    """Get (or create) the circuit breaker registered under ``name``."""
    settings = get_settings()
    with _breakers_lock:
        if name not in _breakers:
            _breakers[name] = CircuitBreaker(
                name=name,
                failure_threshold=settings.circuit_breaker_failure_threshold,
                recovery_timeout=settings.circuit_breaker_recovery_timeout,
            )
        return _breakers[name]


def all_breakers() -> Dict[str, Dict[str, object]]:
    """Snapshot of every breaker, for the monitoring dashboard."""
    with _breakers_lock:
        return {name: breaker.snapshot() for name, breaker in _breakers.items()}
