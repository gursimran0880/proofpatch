"""Keep the conversation inside the model's window without breaking its structure."""

from __future__ import annotations

import json

from proofpatch.messages import Message

STUB = "[old result removed to save space; run the tool again if you need it]"
DROPPED_NOTE = "\n\n[Earlier steps were removed to save space. Edits you made are still in place.]"


def estimate_tokens(messages: list[Message]) -> int:
    """About four characters per token. Good enough to decide when to trim."""
    total = 0
    for message in messages:
        total += len(message.text) + 16
        if message.provider_data is not None:
            total += len(json.dumps(message.provider_data, default=str))
        else:
            total += sum(len(json.dumps(c.arguments, default=str)) for c in message.tool_calls)
    return total // 4


def _round_starts(messages: list[Message]) -> list[int]:
    """A round is an assistant message plus the tool results that answer it."""
    return [index for index, message in enumerate(messages) if message.role == "assistant"]


def trim(messages: list[Message], budget: int, keep_rounds: int = 3) -> list[Message]:
    """Return a copy that fits `budget` tokens if possible. The input is never changed.

    First blank out old tool results, oldest first. If that is not enough, drop whole old
    rounds. A tool call is never separated from its result, which providers reject.
    """
    result = list(messages)
    if estimate_tokens(result) <= budget:
        return result

    starts = _round_starts(result)
    recent = keep_rounds if len(starts) > keep_rounds else 1
    protected_from = starts[-recent] if starts else len(result)
    for index in range(protected_from):
        message = result[index]
        if message.role == "tool" and len(message.text) > len(STUB):
            result[index] = message.model_copy(update={"text": STUB})
            if estimate_tokens(result) <= budget:
                return result

    if len(_round_starts(result)) > 1:
        # Add the note first, so its own length counts toward the budget.
        for index, message in enumerate(result):
            if message.role == "user":
                note = message.text + DROPPED_NOTE
                result[index] = message.model_copy(update={"text": note})
                break
    while estimate_tokens(result) > budget:
        starts = _round_starts(result)
        if len(starts) <= 1:
            break
        del result[starts[0] : starts[1]]
    return result
