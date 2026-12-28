"""JSON over HTTP with a limited number of patient retries."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any

import httpx

from proofpatch.models.base import BadToolCallError, DailyQuotaError, ModelError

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


def is_daily_quota(error: dict[str, Any], retry_after: float | None) -> bool:
    """Groq names the exhausted limit in its message, such as 'tokens per day (TPD)'."""
    if re.search(r"per day|\b[RT]PD\b", str(error.get("message", ""))):
        return True
    return retry_after is not None and retry_after > MAX_WAIT


def asked_wait(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers["retry-after"]))
    except (KeyError, ValueError):
        return None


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
        # (tokens left, tokens allowed per minute, when we learned it)
        self._budget: tuple[float, float, float] | None = None

    def _pause(self, seconds: float, why: str) -> None:
        self._on_wait(seconds, why)
        self._sleep(seconds)

    def _remember_budget(self, response: httpx.Response) -> None:
        try:
            left = float(response.headers["x-ratelimit-remaining-tokens"])
            allowed = float(response.headers["x-ratelimit-limit-tokens"])
        except (KeyError, ValueError):
            return
        self._budget = (left, allowed, self._clock()) if allowed > 0 else None

    def _budget_wait(self, needed: float) -> float:
        """Seconds until the per-minute token budget has refilled enough for this request.

        Waiting first is better than being refused: refused requests can use up the daily limit.
        """
        if self._budget is None:
            return 0.0
        left, allowed, when = self._budget
        available = min(allowed, left + (self._clock() - when) * allowed / 60)
        return min(MAX_WAIT, max(0.0, (min(needed, allowed) - available) * 60 / allowed))

    def post(
        self, path: str, payload: dict[str, Any], reply_tokens: int | None = None
    ) -> dict[str, Any]:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if reply_tokens is not None:
                pause = self._budget_wait(len(json.dumps(payload)) / 4 + reply_tokens)
                if pause >= 1:
                    self._pause(pause, "token budget")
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

            self._remember_budget(response)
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
            if response.status_code == 400 and "failed_generation" in response.text:
                raise BadToolCallError(f"malformed tool call: {message}")
            asked = asked_wait(response)
            if response.status_code == 429 and is_daily_quota(error_body, asked):
                when = f" Try again in {asked / 60:.0f} minutes." if asked else ""
                raise DailyQuotaError(f"the free daily quota is used up.{when} {message}")
            if response.status_code not in RETRY_STATUS or last:
                raise ModelError(f"model server error {response.status_code}: {message}")
            why = "rate limit" if response.status_code == 429 else f"error {response.status_code}"
            # Wait as long as the server asks, else 2, 4, 8... seconds.
            self._pause(min(asked + 1 if asked is not None else 2.0**attempt, MAX_WAIT), why)
        raise ModelError("the model server did not answer")
