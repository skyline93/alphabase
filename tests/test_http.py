"""
tests/test_http.py -- offline tests for the transport layer.

A local mock server stands in for the upstream API, so the tests cover the
behaviour that matters when a source misbehaves: caching, backoff, the
shared cooldown, the circuit breaker and the proxy fallback.

No external network access. Run with:  python -m pytest tests/ -q
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from alphabase.core.http import CircuitOpen, DataUnavailable, HttpClient

STATE = {"flaky": 0, "empty": 0}


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/ok"):
            self._json({"data": {"value": 42}})
        elif self.path.startswith("/flaky"):
            STATE["flaky"] += 1
            if STATE["flaky"] <= 2:
                self.send_response(429)
                self.end_headers()
            else:
                self._json({"data": {"value": "ok"}})
        elif self.path.startswith("/empty"):
            STATE["empty"] += 1
            self._json({"data": None})
        elif self.path.startswith("/hard-fail"):
            self._json({"success": False, "message": "invalid query"})
        else:
            self.send_response(404)
            self.end_headers()


def _server() -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def _client(tmp_path: Path, **kwargs) -> HttpClient:
    options: dict[str, Any] = {
        "ttl": 600,
        "min_interval": 0,
        "base_delay": 0.2,
        "max_delay": 0.4,
        "max_wait": 10,
        "circuit_threshold": 3,
    }
    options.update(kwargs)
    return HttpClient(cache_dir=tmp_path / "http", **options)


def test_returns_payload(tmp_path):
    server, base = _server()
    try:
        client = _client(tmp_path)
        assert client.get_json(f"{base}/ok") == {"data": {"value": 42}}
    finally:
        server.shutdown()


def test_second_call_is_served_from_cache(tmp_path):
    server, base = _server()
    try:
        client = _client(tmp_path)
        client.get_json(f"{base}/ok")
        made = client.requests_made
        client.get_json(f"{base}/ok")
        assert client.requests_made == made, "the second call should not hit the network"
        assert client.stats()["cache_hits"] == 1
    finally:
        server.shutdown()


def test_retries_after_rate_limit(tmp_path):
    server, base = _server()
    STATE["flaky"] = 0
    try:
        client = _client(tmp_path)
        payload = client.get_json(f"{base}/flaky", validator=lambda p: p.get("data") is not None)
        assert payload["data"]["value"] == "ok"
        assert STATE["flaky"] == 3, "two rejections then a success"
        assert client.stats()["rate_limits"] >= 1
    finally:
        server.shutdown()


def test_validation_failure_ends_as_unavailable(tmp_path):
    server, base = _server()
    try:
        client = _client(tmp_path)
        try:
            client.get_json(f"{base}/empty", validator=lambda p: p.get("data") is not None)
        except DataUnavailable:
            pass
        else:
            raise AssertionError("expected DataUnavailable")
    finally:
        server.shutdown()


def test_circuit_breaks_after_repeated_failures(tmp_path):
    server, base = _server()
    try:
        client = _client(tmp_path)
        with contextlib.suppress(DataUnavailable):
            client.get_json(f"{base}/empty", validator=lambda p: p.get("data") is not None)
        assert client.policy.is_open("127.0.0.1"), "the host should be circuit-broken"

        made = client.requests_made
        try:
            client.get_json(f"{base}/empty", validator=lambda p: p.get("data") is not None)
        except CircuitOpen:
            pass
        else:
            raise AssertionError("expected CircuitOpen")
        assert client.requests_made == made, "a broken host must not be requested again"
    finally:
        server.shutdown()


def test_proxy_failure_falls_back_to_direct(tmp_path):
    server, base = _server()
    previous = {k: os.environ.get(k) for k in ("HTTP_PROXY", "HTTPS_PROXY")}
    os.environ["HTTP_PROXY"] = "http://127.0.0.1:9"
    os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"
    try:
        client = _client(tmp_path)
        payload = client.get_json(f"{base}/ok", cache=False)
        assert payload["data"]["value"] == 42
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        server.shutdown()


def test_offline_mode_uses_the_cache(tmp_path):
    server, base = _server()
    try:
        client = _client(tmp_path)
        client.get_json(f"{base}/ok")
        offline = _client(tmp_path, offline=True)
        assert offline.get_json(f"{base}/ok") == {"data": {"value": 42}}
    finally:
        server.shutdown()


def test_explicit_failure_is_not_retried(tmp_path):
    """A response that reports failure is a bad query, not a rate limit."""
    server, base = _server()
    try:
        client = _client(tmp_path)
        try:
            client.get_json(f"{base}/hard-fail")
        except DataUnavailable:
            pass
        else:
            raise AssertionError("expected DataUnavailable")
        assert client.stats()["rate_limits"] == 0, "a bad query must not count as a rate limit"
    finally:
        server.shutdown()


def test_waiting_is_bounded(tmp_path):
    """The total wait must be capped, so the program degrades instead of hanging."""
    server, base = _server()
    try:
        client = _client(tmp_path, max_wait=0.3, base_delay=1.0, max_delay=1.0)
        started = time.monotonic()
        with contextlib.suppress(DataUnavailable):
            client.get_json(f"{base}/empty", validator=lambda p: p.get("data") is not None)
        assert time.monotonic() - started < 10, "the wait must be bounded"
    finally:
        server.shutdown()
