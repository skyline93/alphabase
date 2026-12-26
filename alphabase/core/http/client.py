"""
core/http/client.py -- the generic HTTP client used by every adapter.

Why this layer exists
----------------------
Upstream quote servers enforce strict per-IP rate limits: too many requests in
a short window get the connection dropped outright (RemoteDisconnected), which
surfaces in requests as a ConnectionError/ProxyError. Retrying at that point
only prolongs the ban.

The fix is not "retry harder" but "ask for less, and never give up":
  * the disk cache means the same question is asked once
  * request pacing keeps the upstream happy
  * backoff plus a shared cooldown handles the occasional limit
  * the circuit breaker stops hammering a host that is clearly refusing
  * a broken proxy in the environment falls back to a direct connection
  * every wait is bounded, so the program degrades instead of hanging
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import requests

from .backoff import BackoffPolicy
from .cache import DiskCache
from .errors import (
    CircuitOpen,
    DataUnavailable,
    is_rate_limit_exception,
)

LOG = logging.getLogger("alphabase.net")

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Eastmoney push2 quote hosts drop the connection when requests come too fast
PUSH2_HOST_PATTERN = "push2"


class HttpClient:
    """An HTTP client with caching, pacing, backoff and a circuit breaker."""

    def __init__(
        self,
        cache_dir: str | Path = ".cache/http",
        *,
        ttl: float = 6 * 3600,
        min_interval: float = 1.0,
        max_attempts: int = 6,
        base_delay: float = 5.0,
        max_delay: float = 300.0,
        max_wait: float = 1800.0,
        circuit_threshold: int = 4,
        timeout: tuple[float, float] = (10.0, 60.0),
        offline: bool = False,
        use_proxy: bool = True,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        self.ttl = ttl
        self.max_attempts = max_attempts
        self.timeout = timeout
        self.offline = offline
        self.user_agent = user_agent
        # Force refresh: ignore every cache TTL (expired entries stay as a fallback)
        self.force_refresh = False

        self._use_proxy = use_proxy
        self._session: requests.Session | None = None

        self.cache = DiskCache(cache_dir, ttl=ttl, force_refresh=self.force_refresh)
        self.policy = BackoffPolicy(
            min_interval=min_interval,
            base_delay=base_delay,
            max_delay=max_delay,
            max_wait=max_wait,
            circuit_threshold=circuit_threshold,
        )

        # Run statistics, reported in the fetch log
        self.requests_made = 0

    # ------------------------------------------------------------------
    # session
    # ------------------------------------------------------------------
    @staticmethod
    def host_of(url: str) -> str:
        from urllib.parse import urlsplit

        return (urlsplit(url).hostname or url).lower()

    def _session_obj(self) -> requests.Session:
        if self._session is None:
            s = requests.Session()
            s.headers.update(
                {
                    "User-Agent": self.user_agent,
                    "Accept": "application/json, text/plain, */*",
                    "Accept-Language": "zh-CN,zh;q=0.9",
                    "Connection": "keep-alive",
                }
            )
            if not self._use_proxy:
                s.trust_env = False
            self._session = s
        return self._session

    def _disable_proxy(self) -> None:
        if self._use_proxy:
            LOG.warning("The proxy is unusable, later requests will use a direct connection")
            self._use_proxy = False
            if self._session is not None:
                self._session.close()
            self._session = None

    # ------------------------------------------------------------------
    # pacing
    # ------------------------------------------------------------------
    def _sleep(self, seconds: float, host: str, reason: str) -> None:
        if seconds <= 0:
            return
        self.policy.note_wait(host, seconds)
        if self.policy.wait_budget_exceeded:
            raise DataUnavailable(
                f"{host} accumulated wait exceeded the limit of {self.policy.max_wait:.0f}s, "
                f"giving up on retrying"
            )
        LOG.info("Waiting %.1fs before continuing (%s): %s", seconds, host, reason)
        time.sleep(seconds)

    def _wait_turn(self, host: str) -> None:
        wait = self.policy.wait_time(host)
        if wait > 0:
            self._sleep(wait, host, "request interval / rate-limit cooldown")
        self.policy.mark_request(host)

    def _register_rate_limit(self, host: str, attempt: int, label: str) -> None:
        delay = self.policy.register_rate_limit(host, attempt)
        LOG.warning(
            "Rate limit hit: %s (attempt %d), retrying in %s: %s",
            host,
            attempt,
            f"{delay:.0f}s",
            label,
        )

    # ------------------------------------------------------------------
    # JSON requests
    # ------------------------------------------------------------------
    def get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        *,
        ttl: float | None = None,
        cache: bool = True,
        validator: Callable[[Any], bool] | None = None,
        label: str | None = None,
        host: str | None = None,
        allow_stale: bool = True,
    ) -> Any:
        """
        A cached JSON request with backoff.

        :param validator: custom validation; returning False is treated as
            "intercepted by the rate limiter" and triggers a backoff retry
        :param allow_stale: whether expired cache content may be returned when
            the request fails outright
        """
        host = host or self.host_of(url)
        label = label or f"{host} {url}"
        ttl = self.ttl if ttl is None else ttl
        key = self.cache.make_key(url, params)

        stale = None
        if cache:
            payload, age = self.cache.read_json(key)
            if payload is not None:
                if age <= ttl and not self.force_refresh:
                    self.cache.hits += 1
                    LOG.debug("Cache hit: %s (age=%.0fs)", label, age)
                    return payload
                stale = payload
        if self.offline:
            if stale is not None:
                LOG.warning("Offline mode, using the stale cache: %s", label)
                return stale
            raise DataUnavailable(f"Offline mode and no usable cache: {label}")
        if self.policy.is_open(host):
            if stale is not None and allow_stale:
                LOG.warning(
                    "%s is circuit-broken, falling back to the stale cache: %s", host, label
                )
                return stale
            raise CircuitOpen(f"{host} is circuit-broken, skipping the request: {label}")

        last_error: BaseException | None = None
        for attempt in range(1, self.max_attempts + 1):
            if self.policy.is_open(host):
                break  # already circuit-broken, stop requesting
            self._wait_turn(host)
            try:
                self.requests_made += 1
                resp = self._session_obj().get(url, params=params, timeout=self.timeout)
            except requests.exceptions.ProxyError as exc:
                # The proxy is unusable: retry with a direct connection, not counted as a rate limit
                last_error = exc
                LOG.warning(
                    "Proxy unusable, retrying with a direct connection: %s (%s)", label, exc
                )
                self._disable_proxy()
                continue
            except Exception as exc:
                last_error = exc
                if is_rate_limit_exception(exc):
                    self._register_rate_limit(host, attempt, label)
                else:
                    self._sleep(
                        self.policy.delay(attempt), host, f"{label} request raised an exception"
                    )
                continue

            if resp.status_code in (429, 403):
                last_error = RuntimeError(f"HTTP {resp.status_code}")
                self._register_rate_limit(host, attempt, label)
                continue
            if resp.status_code >= 500:
                last_error = RuntimeError(f"HTTP {resp.status_code}")
                self._sleep(self.policy.delay(attempt), host, f"{label} server-side error")
                continue

            try:
                payload = resp.json()
            except ValueError as exc:
                last_error = exc
                if PUSH2_HOST_PATTERN in host:
                    # push2 often returns an empty page / non-JSON body when rate limited
                    self._register_rate_limit(host, attempt, label)
                else:
                    self._sleep(self.policy.delay(attempt), host, f"{label} response is not JSON")
                continue

            if isinstance(payload, dict) and payload.get("success") is False:
                # The endpoint explicitly reports a failure (wrong query, no data, ...).
                # That is not rate limiting: stop immediately, without backoff and without
                # counting it towards the circuit breaker, so other endpoints on the
                # same host are not dragged down.
                msg = (
                    payload.get("message")
                    or payload.get("msg")
                    or "the interface returned a failure"
                )
                last_error = RuntimeError(f"Interface returned a failure: {msg}")
                LOG.error("%s %s", label, last_error)
                break

            if validator is not None and not validator(payload):
                last_error = RuntimeError(
                    "The response content does not match expectations (possibly intercepted by the rate limiter)"
                )
                self._register_rate_limit(host, attempt, label)
                continue

            if cache:
                self.cache.write_json(key, payload)
            self.policy.reset_host(host)
            return payload

        if stale is not None and allow_stale:
            LOG.warning(
                "%s could not be fetched, falling back to the stale cache: %s", label, last_error
            )
            return stale
        raise DataUnavailable(f"{label} could not be fetched: {last_error}") from last_error

    # ------------------------------------------------------------------
    def stats(self) -> dict[str, Any]:
        return {
            "requests_made": self.requests_made,
            "cache_hits": self.cache.hits,
            "rate_limits": self.policy.rate_limits,
            "waited_seconds": round(self.policy.total_waited, 1),
        }
