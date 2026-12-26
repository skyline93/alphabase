"""
core/http/cache.py -- the on-disk response cache.

Two kinds of payloads are cached:
  * JSON responses (raw endpoint answers)
  * pickled DataFrames (results of akshare calls)

The cache exists for two different reasons, and they should not be confused:
  * HTTP cache -- fewer requests to the upstream source
  * data store  -- a long-lived, queryable, versioned set of facts
This module implements the first one only.
"""

from __future__ import annotations

import hashlib
import json
import logging
import pickle  # nosec B403 - the cache only reads files this package wrote
import time
from pathlib import Path
from typing import Any

import pandas as pd

LOG = logging.getLogger("alphabase.net")


class DiskCache:
    """Content-addressed cache for HTTP responses and DataFrames."""

    def __init__(
        self, root: str | Path, *, ttl: float = 6 * 3600, force_refresh: bool = False
    ) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.dataframe_root = self.root.parent / "df"
        self.dataframe_root.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl
        self.force_refresh = force_refresh
        self.hits = 0

    # -- keys ------------------------------------------------------------
    @staticmethod
    def make_key(url: str, params: dict[str, Any] | None) -> str:
        raw = json.dumps(
            {"url": url, "params": params or {}},
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        )
        # A cache key, not a security primitive: collisions would merely show up
        # as a wrong cache hit, and the payload is re-fetched when it fails to
        # parse. usedforsecurity=False states that to the scanner and to a reader.
        return hashlib.sha1(raw.encode("utf-8"), usedforsecurity=False).hexdigest()

    def _json_path(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def _frame_path(self, key: str) -> Path:
        return self.dataframe_root / f"{key}.pkl"

    # -- JSON ------------------------------------------------------------
    def read_json(self, key: str) -> tuple[Any, float]:
        """Return (payload, age in seconds). The payload is None when absent."""
        path = self._json_path(key)
        if not path.exists():
            return None, float("inf")
        try:
            with path.open("r", encoding="utf-8") as fp:
                blob = json.load(fp)
        except (OSError, ValueError):
            return None, float("inf")
        age = time.time() - float(blob.get("ts", 0))
        return blob.get("payload"), age

    def write_json(self, key: str, payload: Any) -> None:
        path = self._json_path(key)
        try:
            tmp = path.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as fp:
                json.dump(
                    {"ts": time.time(), "payload": payload}, fp, ensure_ascii=False, default=str
                )
            tmp.replace(path)
        except (OSError, TypeError, ValueError) as exc:
            LOG.debug("Failed to write the cache (ignored): %s", exc)

    # -- DataFrame -------------------------------------------------------
    def read_dataframe(self, key: str) -> tuple[pd.DataFrame | None, float]:
        """Return (frame, age in seconds). The frame is None when absent."""
        path = self._frame_path(key)
        if not path.exists():
            return None, float("inf")
        try:
            age = time.time() - path.stat().st_mtime
            with path.open("rb") as fp:
                # nosec B301 - a cache file, written by this package into its own
                # directory; a corrupted one fails the parse and is ignored.
                return pickle.load(fp), age  # nosec B301
        except (OSError, pickle.PickleError, EOFError, AttributeError, ValueError):
            return None, float("inf")

    def write_dataframe(self, key: str, df: pd.DataFrame) -> None:
        path = self._frame_path(key)
        try:
            tmp = path.with_suffix(".tmp")
            with tmp.open("wb") as fp:
                pickle.dump(df, fp)
            tmp.replace(path)
        except (OSError, pickle.PickleError) as exc:
            LOG.debug("Failed to write the DataFrame cache (ignored): %s", exc)
