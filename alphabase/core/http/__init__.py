"""
core/http/__init__.py -- the HTTP layer of the data foundation.

Public API::

    from alphabase.core.http import HttpClient, DataUnavailable, CircuitOpen

The client is the only component that talks to the network. Adapters use it,
and they never see requests, retries or cache files.
"""

from .akshare import AkshareClient
from .backoff import BackoffPolicy
from .cache import DiskCache
from .client import DEFAULT_USER_AGENT, HttpClient
from .errors import (
    CircuitOpen,
    DataUnavailable,
    RateLimited,
    disable_akshare_proxy,
    is_closed_without_response,
    is_rate_limit_exception,
)

__all__ = [
    "DEFAULT_USER_AGENT",
    "AkshareClient",
    "BackoffPolicy",
    "CircuitOpen",
    "DataUnavailable",
    "DiskCache",
    "HttpClient",
    "RateLimited",
    "disable_akshare_proxy",
    "is_closed_without_response",
    "is_rate_limit_exception",
]
