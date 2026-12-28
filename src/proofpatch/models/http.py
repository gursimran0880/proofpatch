"""JSON over HTTP with a limited number of patient retries."""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from typing import Any

import httpx

from proofpatch.models.base import DailyQuotaError, ModelError

RETRY_STATUS = frozenset({408, 429, 500, 502, 503, 504})
MAX_ATTEMPTS = 5
MAX_WAIT = 65.0  # Per-minute quotas clear within a minute, so longer waits are pointless.


def _error_body(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    if isinstance(body, list) and body:
        body = body[0]
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return error
    return {"message": error} if isinstance(error, str) else {}


def _details(error: dict[str, Any]) -> list[dict[str, Any]]:
    details = error.get("details")
    return [d for d in details if isinstance(d, dict)] if isinstance(details, list) else []


def is_daily_quota(error: dict[str, Any]) -> bool:
    for detail in _details(error):
        for violation in detail.get("violations") or []:
            if (
                isinstance(violation, dict)
                and "perday" in str(violation.get("quotaId", "")).lower()
            ):
                return True
    return False


def wait_seconds(response: httpx.Response, error: dict[str, Any], attempt: int) -> float:
    """Use the wait the server asks for, else back off 2, 4, 8... seconds."""
    asked: float | None = None
    for detail in _details(error):
        match = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(detail.get("retryDelay", "")))
        if match:
            asked = float(match.group(1)) + 1
    header = response.headers.get("retry-after", "")
    if asked is None and header.isdigit():
        asked = float(header)
    return min(asked if asked is not None else 2.0**attempt, MAX_WAIT)


class JsonClient:
    def __init__(
        self,
        base_url: str,
        headers: dict[str, str] | None = None,
        timeout: float = 120.0,
        requests_per_minute: float | None = None,
        on_wait: Callable[[float, str], None] | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        # trust_env=False: no proxy or .netrc from the environment sees the key.
        # follow_redirects stays off, so the key is never sent to another host.
        self._client = httpx.Client(
            base_url=base_url, headers=headers, timeout=timeout, transport=transport,
            trust_env=False,
        )  # fmt: skip
        self._gap = 60.0 / requests_per_minute if requests_per_minute else 0.0
        self._on_wait = on_wait or (lambda seconds, why: None)
        self._sleep = sleep
        self._clock = clock
        self._last_sent = float("-inf")

    def _pause(self, seconds: float, why: str) -> None:
        self._on_wait(seconds, why)
        self._sleep(seconds)

    def post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            gap = self._last_sent + self._gap - self._clock()
            if gap > 0:
                self._sleep(gap)
            self._last_sent = self._clock()
            last = attempt == MAX_ATTEMPTS
            try:
                response = self._client.post(path, json=payload)
            except httpx.ConnectError as error:
                raise ModelError("cannot connect to the model server") from error
            except httpx.TransportError as error:
                if last:
                    raise ModelError(f"network problem: {type(error).__name__}") from error
                self._pause(2.0**attempt, "network problem")
                continue

            if response.is_success:
                try:
                    body = response.json()
                except ValueError as error:
                    raise ModelError("the model server sent something that is not JSON") from error
                if not isinstance(body, dict):
                    raise ModelError("the model server sent an unexpected reply")
                return body

            error_body = _error_body(response)
            message = str(error_body.get("message") or response.reason_phrase)[:300]
            if response.status_code == 429 and is_daily_quota(error_body):
                raise DailyQuotaError(f"today's free quota is used up: {message}")
            if response.status_code not in RETRY_STATUS or last:
                raise ModelError(f"model server error {response.status_code}: {message}")
            why = "rate limit" if response.status_code == 429 else f"error {response.status_code}"
            self._pause(wait_seconds(response, error_body, attempt), why)
        raise ModelError("the model server did not answer")
