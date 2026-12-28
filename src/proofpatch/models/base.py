from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from proofpatch.messages import Message, ModelReply
from proofpatch.tools import ToolSpec


class ModelError(Exception):
    """The model could not answer. The text is safe to show and never contains the key."""


class DailyQuotaError(ModelError):
    """The free quota for today is used up. Waiting a minute will not help."""


class BadToolCallError(ModelError):
    """The service refused the reply because its tool call was malformed. Worth another try."""


class Model(Protocol):
    name: str
    context_tokens: int  # How much conversation to send at most.

    def complete(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> ModelReply: ...
