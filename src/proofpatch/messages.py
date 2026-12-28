"""The conversation format shared by the loop, the context trimmer and every provider."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolCall(BaseModel):
    id: str
    name: str
    # Deliberately untyped: arguments come from the model and are validated per tool.
    arguments: Any = Field(default_factory=dict)


class Message(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    # Set on role="tool" only: which call this answers.
    tool_call_id: str | None = None
    tool_name: str | None = None
    # A provider's own copy of its reply. Gemini rejects a history whose thought signatures
    # were dropped, so the reply is sent back exactly as it arrived.
    provider_data: Any = None


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0


class ModelReply(BaseModel):
    message: Message
    usage: Usage = Field(default_factory=Usage)
