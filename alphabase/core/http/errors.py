"""
core/http/errors.py -- error types and failure classification for the HTTP layer.

The distinction that matters: a rate limit must be handled by *waiting*, while
a wrong query must be handled by *stopping*. Conflating them is what turns a
single malformed request into a full outage of every endpoint on that host.
"""

from __future__ import annotations

import logging
from http.client import RemoteDisconnected

import requests

LOG = logging.getLogger("alphabase.net")


class DataUnavailable(RuntimeError):
    """
    The data could not be fetched (retried, or degraded, and still unavailable).

    The upper layer is expected to catch this and degrade, never to crash.
    """


class RateLimited(DataUnavailable):
    """The data source rate limited or banned this client."""


class CircuitOpen(DataUnavailable):
    """This host is circuit-broken and will not be requested again in this run."""


def is_closed_without_response(exc: BaseException) -> bool:
    """
    Whether the exception chain contains a "server dropped the connection without
    responding" error -- the typical signature of an upstream rate limit.
    """
    stack, seen = [exc], set()
    while stack:
        e = stack.pop()
        if id(e) in seen:
            continue
        seen.add(id(e))
        if isinstance(e, (RemoteDisconnected, ConnectionResetError)):
            return True
        stack.extend(x for x in e.args if isinstance(x, BaseException))
        stack.extend(x for x in (e.__cause__, e.__context__) if x is not None)
    return False


def is_rate_limit_exception(exc: BaseException) -> bool:
    """Whether the exception means "rate limit" rather than ordinary network jitter."""
    if isinstance(exc, RateLimited):
        return True
    # akshare raises Push2RateLimitError / RateLimitError for its own detection
    if type(exc).__name__ in ("Push2RateLimitError", "RateLimitError"):
        return True
    return isinstance(exc, requests.exceptions.ConnectionError)


def disable_akshare_proxy() -> None:
    """
    Make akshare's internal requests go direct.

    akshare inherits the proxy from the environment variables; an empty proxy
    string overrides the environment, which is equivalent to a direct connection.
    """
    try:
        from akshare.utils.context import config as ak_config

        ak_config.set_proxies({"http": "", "https": ""})
        LOG.warning("Switched akshare requests to a direct connection")
    except Exception:
        LOG.debug("Failed to force a direct connection for akshare (ignored)", exc_info=True)
