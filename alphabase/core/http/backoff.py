"""
core/http/backoff.py -- throttling, backoff, cooldown and circuit breaking.

The rule this module implements: **one host, one clock**. When a host starts
rate limiting, every later request to that host has to respect the same
cooldown deadline. If each caller retried on its own schedule, the ban would
keep being extended by the retries themselves.
"""

from __future__ import annotations

import logging
import random
import time

LOG = logging.getLogger("alphabase.net")


class BackoffPolicy:
    """Per-host request pacing, backoff and circuit state."""

    def __init__(
        self,
        *,
        min_interval: float = 1.0,
        base_delay: float = 5.0,
        max_delay: float = 300.0,
        max_wait: float = 1800.0,
        circuit_threshold: int = 4,
    ) -> None:
        self.min_interval = min_interval
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.max_wait = max_wait
        self.circuit_threshold = circuit_threshold

        self._last_request_at: dict[str, float] = {}
        self._blocked_until: dict[str, float] = {}
        self._failures: dict[str, int] = {}
        self._circuit: dict[str, bool] = {}
        self._waited: dict[str, float] = {}
        self.rate_limits = 0

    # -- pacing ----------------------------------------------------------
    def delay(self, attempt: int, *, rate_limit: bool = False) -> float:
        """Seconds to wait before the given attempt (1-based)."""
        base = self.base_delay if rate_limit else max(1.0, self.base_delay / 2)
        value = base * (2 ** (attempt - 1))
        value = min(value, self.max_delay)
        # nosec B311 - jitter must be unpredictable to the caller, which is the
        # opposite of what a cryptographic generator would be useful for here.
        return value * (1.0 + random.uniform(-0.15, 0.25))  # nosec B311

    def wait_time(self, host: str) -> float:
        """Seconds until the next request to ``host`` may be sent."""
        now = time.time()
        interval = self.min_interval * (1.0 + random.uniform(0.0, 0.3))  # nosec B311
        target = max(
            self._blocked_until.get(host, 0.0),
            self._last_request_at.get(host, 0.0) + interval,
        )
        return max(0.0, target - now)

    def mark_request(self, host: str) -> None:
        self._last_request_at[host] = time.time()

    # -- cooldown / circuit ----------------------------------------------
    def register_rate_limit(self, host: str, attempt: int) -> float:
        """Record a rate limit and return the cooldown that was applied."""
        delay = self.delay(attempt, rate_limit=True)
        self._blocked_until[host] = max(self._blocked_until.get(host, 0.0), time.time() + delay)
        self._failures[host] = self._failures.get(host, 0) + 1
        self.rate_limits += 1
        if self._failures[host] >= self.circuit_threshold:
            self._circuit[host] = True
            LOG.error(
                "Host %s failed %d times in a row, it will not be requested again during this run",
                host,
                self._failures[host],
            )
        return delay

    def is_open(self, host: str) -> bool:
        return bool(self._circuit.get(host))

    def reset_host(self, host: str) -> None:
        self._failures.pop(host, None)
        self._blocked_until.pop(host, 0.0)

    # -- accounting ------------------------------------------------------
    def note_wait(self, host: str, seconds: float) -> None:
        self._waited[host] = self._waited.get(host, 0.0) + seconds

    @property
    def total_waited(self) -> float:
        return sum(self._waited.values())

    @property
    def wait_budget_exceeded(self) -> bool:
        return self.total_waited > self.max_wait
