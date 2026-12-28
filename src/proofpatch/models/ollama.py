"""Local models through Ollama's /api/chat."""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from proofpatch.messages import Message, ModelReply, ToolCall, Usage
from proofpatch.models.base import ModelError
from proofpatch.models.http import JsonClient
from proofpatch.tools import ToolSpec


def to_chat(messages: Sequence[Message]) -> list[dict[str, Any]]:
    chat: list[dict[str, Any]] = []
    for message in messages:
        item: dict[str, Any] = {"role": message.role, "content": message.text}
        if message.role == "tool":
            item["tool_name"] = message.tool_name
        if message.tool_calls:
            item["tool_calls"] = [
                {"type": "function", "function": {"name": c.name, "arguments": c.arguments}}
                for c in message.tool_calls
            ]
        chat.append(item)
    return chat


def parse_reply(body: dict[str, Any]) -> ModelReply:
    raw = body.get("message")
    if not isinstance(raw, dict):
        raise ModelError("Ollama sent a reply without a message")
    tool_calls = []
    for item in raw.get("tool_calls") or []:
        function = item.get("function") or {}
        tool_calls.append(
            ToolCall(
                id=f"local-{uuid.uuid4().hex[:8]}",
                name=str(function.get("name", "")),
                arguments=function.get("arguments") or {},
            )
        )
    return ModelReply(
        message=Message(
            role="assistant", text=str(raw.get("content") or ""), tool_calls=tool_calls
        ),
        usage=Usage(
            input_tokens=int(body.get("prompt_eval_count") or 0),
            output_tokens=int(body.get("eval_count") or 0),
        ),
    )


class OllamaModel:
    context_tokens = 12_000

    def __init__(
        self,
        model: str,
        host: str | None = None,
        context_window: int = 16_384,
        on_wait: Callable[[float, str], None] | None = None,
        **client_options: Any,
    ) -> None:
        host = host or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434"
        if "://" not in host:
            host = f"http://{host}"
        self.name = f"ollama:{model}"
        self._model = model
        self._context_window = context_window
        self._client = JsonClient(host, timeout=600.0, on_wait=on_wait, **client_options)

    def complete(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> ModelReply:
        payload = {
            "model": self._model,
            "messages": to_chat(messages),
            "stream": False,
            "options": {"num_ctx": self._context_window},
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.json_schema(),
                    },
                }
                for tool in tools
            ],
        }
        try:
            return parse_reply(self._client.post("/api/chat", payload))
        except ModelError as error:
            if "cannot connect" in str(error):
                raise ModelError("Ollama is not running. Start it, then try again") from error
            raise
