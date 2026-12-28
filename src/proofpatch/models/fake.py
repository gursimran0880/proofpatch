"""A scripted model, so tests are free, instant and repeatable."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from proofpatch.messages import Message, ModelReply, ToolCall, Usage
from proofpatch.models.base import ModelError
from proofpatch.tools import ToolSpec

Turn = Message | ModelError | Callable[[Sequence[Message]], Message]


def say(text: str) -> Message:
    return Message(role="assistant", text=text)


def call(name: str, **arguments: object) -> Message:
    return calls((name, arguments))


def calls(*items: tuple[str, object]) -> Message:
    return Message(
        role="assistant",
        tool_calls=[
            ToolCall(id=f"call-{index}", name=name, arguments=arguments)
            for index, (name, arguments) in enumerate(items)
        ],
    )


class FakeModel:
    name = "fake:scripted"
    context_tokens = 30_000

    def __init__(self, turns: Sequence[Turn]) -> None:
        self._turns = list(turns)
        self.seen: list[list[Message]] = []

    def complete(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> ModelReply:
        self.seen.append(list(messages))
        if not self._turns:
            raise ModelError("the script has no more turns")
        turn = self._turns.pop(0)
        if isinstance(turn, ModelError):
            raise turn
        message = turn if isinstance(turn, Message) else turn(messages)
        return ModelReply(message=message, usage=Usage(input_tokens=10, output_tokens=5))
