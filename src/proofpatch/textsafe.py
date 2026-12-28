"""Make untrusted text safe to show and to store."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

# Bidirectional controls can make a diff read differently from what it does (CVE-2021-42574).
_BIDI_OR_ZERO_WIDTH = "\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff"
_UNSAFE = re.compile(f"[\x00-\x08\x0b-\x1f\x7f-\x9f{_BIDI_OR_ZERO_WIDTH}]")


def visible(text: str) -> str:
    """Replace terminal escapes and invisible characters with a visible form.

    Without this, code or test output could redraw the approval screen.
    """
    text = text.replace("\r\n", "\n")
    return _UNSAFE.sub(lambda match: f"\\u{ord(match.group()):04x}", text)


def shorten(text: str, limit: int) -> str:
    """Keep the start and the end: pytest puts its summary last."""
    if len(text) <= limit:
        return text
    head = limit // 3
    tail = limit - head
    dropped = len(text) - limit
    return f"{text[:head]}\n[... {dropped} characters left out ...]\n{text[-tail:]}"


_KEY_SHAPES = re.compile(
    r"AIza[0-9A-Za-z_\-]{20,}"
    r"|AQ\.[0-9A-Za-z_\-]{20,}"
    r"|gh[pousr]_[0-9A-Za-z]{20,}"
    r"|github_pat_[0-9A-Za-z_]{20,}"
    r"|gsk_[0-9A-Za-z]{20,}"
    r"|org_[0-9a-z]{20,}"  # Groq puts the account id in its rate limit messages.
    r"|sk-[0-9A-Za-z_\-]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.DOTALL,
)

REDACTED = "[REDACTED]"


class Redactor:
    """Remove known secret values, and anything shaped like a common key."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        self._secrets = sorted({s for s in secrets if s and len(s) >= 6}, key=len, reverse=True)

    def text(self, value: str) -> str:
        for secret in self._secrets:
            value = value.replace(secret, REDACTED)
        return _KEY_SHAPES.sub(REDACTED, value)

    def data(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, dict):
            return {self.text(str(key)): self.data(item) for key, item in value.items()}
        if isinstance(value, list | tuple):
            return [self.data(item) for item in value]
        return value
