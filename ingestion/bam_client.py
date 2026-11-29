"""Small HTTP client for the Bank Al-Maghrib developer APIs.

- one client per subscription key (each key has its own rate limit),
- spaces calls out and honours Retry-After on HTTP 429,
- never prints or stores the key.
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = os.environ.get("BAM_API_BASE", "https://api.centralbankofmorocco.ma")
MIN_INTERVAL_S = float(os.environ.get("BAM_MIN_INTERVAL_S", "13"))


class QuotaExceeded(Exception):
    """The API refuses further calls for now (quota or repeated rate limiting)."""


class ApiError(Exception):
    """Any other non-recoverable API answer (bad key, server error...)."""


class BamClient:
    def __init__(self, key_env_var: str, sleep=time.sleep, clock=time.monotonic):
        self.key = os.environ.get(key_env_var, "").strip()
        if not self.key:
            raise ApiError(f"missing environment variable {key_env_var}")
        self._sleep = sleep
        self._clock = clock
        self._last_call = None
        self.calls = 0

    def _wait_turn(self):
        if self._last_call is not None:
            elapsed = self._clock() - self._last_call
            if elapsed < MIN_INTERVAL_S:
                self._sleep(MIN_INTERVAL_S - elapsed)
        self._last_call = self._clock()

    def get(self, path: str, params: dict) -> list:
        """Return the JSON rows of one call ([] for 'no data' answers)."""
        url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params)}"
        for attempt in range(5):
            self._wait_turn()
            self.calls += 1
            req = urllib.request.Request(url, headers={
                "Ocp-Apim-Subscription-Key": self.key,
                "Accept": "application/json",
                "User-Agent": "bam-dirham-pipeline",
            })
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    body = resp.read().decode("utf-8", errors="replace")
                    if resp.status == 204 or not body.strip():
                        return []
                    data = json.loads(body)
                    return data if isinstance(data, list) else [data]
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    wait = int(e.headers.get("Retry-After") or 60) + 2
                    self._sleep(wait)
                    continue
                if e.code == 403:
                    raise QuotaExceeded(f"HTTP 403 on {path}") from None
                if e.code >= 500:
                    self._sleep(30 * (attempt + 1))
                    continue
                raise ApiError(f"HTTP {e.code} on {path}") from None
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
                # Network hiccup: wait and retry. The exception text is not kept.
                self._sleep(30 * (attempt + 1))
                continue
        raise QuotaExceeded(f"gave up on {path} after 5 attempts")
