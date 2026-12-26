"""
core/http/akshare.py -- calling akshare through the shared HTTP plumbing.

akshare is the data source, not the transport: it owns the endpoint details
and the column names, while the caching, pacing and backoff live in the
client. Keeping the two apart means a change in akshare stays in the
adapters, and a change in the transport stays in the client.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import pandas as pd
import requests

from .client import HttpClient
from .errors import (
    CircuitOpen,
    DataUnavailable,
    disable_akshare_proxy,
    is_closed_without_response,
    is_rate_limit_exception,
)

LOG = logging.getLogger("alphabase.net")


class AkshareClient(HttpClient):
    """An HTTP client that can also call akshare functions with caching."""

    # ------------------------------------------------------------------
    # akshare calls
    # ------------------------------------------------------------------
    def call_dataframe(
        self,
        func: Callable[..., pd.DataFrame],
        *,
        ttl: float | None = None,
        label: str | None = None,
        host: str | None = None,
        cache: bool = True,
        **kwargs: Any,
    ) -> pd.DataFrame:
        """
        Call an akshare function and cache the result; on failure retry with the same
        backoff strategy, and raise DataUnavailable when it fails for good (the upper
        layer degrades on it).
        """
        ttl = self.ttl if ttl is None else ttl
        label = label or f"{func.__name__}{kwargs if kwargs else ''}"
        host = host or self.host_of("https://" + getattr(func, "__module__", "x"))
        key = self.cache.make_key(f"ak:{func.__module__}.{func.__name__}", kwargs)

        stale: pd.DataFrame | None = None
        if cache:
            df, age = self.cache.read_dataframe(key)
            if df is not None:
                if age <= ttl and not self.force_refresh:
                    self.cache.hits += 1
                    LOG.debug("DataFrame cache hit: %s (age=%.0fs)", label, age)
                    return df
                stale = df
        if self.offline:
            if stale is not None:
                LOG.warning("Offline mode, using the stale cache: %s", label)
                return stale
            raise DataUnavailable(f"Offline mode and no usable cache: {label}")
        if self.policy.is_open(host):
            if stale is not None:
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
                df = func(**kwargs)
            except requests.exceptions.ProxyError as exc:
                # The proxy is unusable: retry with a direct connection, not counted as a rate limit
                last_error = exc
                LOG.warning(
                    "Proxy unusable (akshare request), retrying with a direct connection: %s (%s)",
                    label,
                    exc,
                )
                disable_akshare_proxy()
                continue
            except Exception as exc:
                last_error = exc
                if is_rate_limit_exception(exc) or is_closed_without_response(exc):
                    self._register_rate_limit(host, attempt, label)
                else:
                    self._sleep(
                        self.policy.delay(attempt), host, f"{label} call raised an exception"
                    )
                continue
            if df is None:
                df = pd.DataFrame()
            if cache:
                self.cache.write_dataframe(key, df)
            self.policy.reset_host(host)
            return df

        if stale is not None:
            LOG.warning(
                "%s could not be fetched, falling back to the stale cache: %s", label, last_error
            )
            return stale
        raise DataUnavailable(f"{label} could not be fetched: {last_error}") from last_error
