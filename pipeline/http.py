"""HTTP client shared by all adapters: retries, timeouts, a polite User-Agent, and key removal."""

from __future__ import annotations

import os
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

SECRET_PARAMS = {"key", "apikey", "api_key", "api-key", "token", "access_token", "subscription-key", "client_secret"}

USER_AGENT = os.environ.get(
    "SITUATION_USER_AGENT",
    "gb-situation-monitor/0.1 (personal open-data dashboard; https://github.com/CR90-IV/whats-the-situation)",
)


def redact_url(url: str) -> str:
    """Remove secret query parameters so that a URL is safe to store or show."""
    parts = urlsplit(url)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in SECRET_PARAMS]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q, safe=",:/[]"), parts.fragment))


class FetchError(RuntimeError):
    pass


class Http:
    """Thin wrapper on httpx.Client. Records every URL requested (redacted) for provenance."""

    def __init__(self, timeout: float = 30.0, retries: int = 3, backoff: float = 2.0):
        self.client = httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        )
        self.retries = retries
        self.backoff = backoff
        self.requested: list[str] = []
        self._memo: dict[str, httpx.Response] = {}

    def get(self, url: str, *, headers: dict | None = None, accept_json: bool = False) -> httpx.Response:
        if url in self._memo:
            return self._memo[url]
        hdrs = dict(headers or {})
        if accept_json:
            hdrs.setdefault("Accept", "application/json")
        last: Exception | None = None
        for attempt in range(self.retries):
            try:
                r = self.client.get(url, headers=hdrs)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise FetchError(f"HTTP {r.status_code} from {redact_url(url)}")
                if r.status_code >= 400:
                    # Client errors do not improve on retry.
                    raise FetchError(f"HTTP {r.status_code} from {redact_url(url)}: {r.text[:200]}")
                self.requested.append(redact_url(url))
                self._memo[url] = r
                return r
            except (httpx.HTTPError, FetchError) as e:
                last = e
                if isinstance(e, FetchError) and "HTTP 4" in str(e) and "HTTP 429" not in str(e):
                    break
                time.sleep(self.backoff * (attempt + 1))
        raise FetchError(str(last))

    def close(self) -> None:
        self.client.close()
