"""An append-only JSONL log of everything that happened in a run."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from proofpatch.textsafe import Redactor

Listener = Callable[[dict[str, Any]], None]


class SessionLog:
    def __init__(
        self,
        path: Path | None,
        redactor: Redactor | None = None,
        listener: Listener | None = None,
    ) -> None:
        self._redactor = redactor or Redactor()
        self._listener = listener
        self._started = time.monotonic()
        self._file = path.open("a", encoding="utf-8", newline="\n") if path else None

    def write(self, kind: str, **fields: Any) -> None:
        event = {"type": kind, "at": round(time.monotonic() - self._started, 2), **fields}
        event = self._redactor.data(event)  # The one gate: nothing is stored or shown before it.
        if self._file:
            self._file.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
            self._file.flush()
        if self._listener:
            self._listener(event)

    def close(self) -> None:
        if self._file:
            self._file.close()
            self._file = None

    def __enter__(self) -> SessionLog:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
