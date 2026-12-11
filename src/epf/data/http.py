"""Small, polite HTTP helper shared by all data sources (retries, backoff, rate limit)."""

from __future__ import annotations

import time
from typing import Any

import requests

USER_AGENT = "epf-research/0.1 (+https://github.com/kvakuz/energy-price-forecasting)"
MIN_INTERVAL_S = 0.5  # never hit a public API faster than this

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT
_last_call = 0.0


def get_json(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    retries: int = 4,
    backoff_s: float = 2.0,
    timeout_s: float = 60.0,
) -> Any:
    """GET a JSON document, retrying on network errors, 429 and 5xx responses."""
    global _last_call
    for attempt in range(retries + 1):
        wait = MIN_INTERVAL_S - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        try:
            resp = _session.get(url, params=params, timeout=timeout_s)
        except requests.RequestException:
            if attempt == retries:
                raise
        else:
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == retries:
                    resp.raise_for_status()
            else:
                resp.raise_for_status()
                return resp.json()
        time.sleep(backoff_s * 2**attempt)
    raise RuntimeError("unreachable")  # pragma: no cover
