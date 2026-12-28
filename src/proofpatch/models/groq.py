"""Open models hosted by Groq, through its OpenAI-compatible chat API."""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from proofpatch.messages import Message, ModelReply, ToolCall, Usage
from proofpatch.models.base import ModelError
from proofpatch.models.http import JsonClient
from proofpatch.tools import ToolSpec

BASE_URL = "https://api.groq.com"
MAX_OUTPUT_TOKENS = 2_500


def to_chat(messages: Sequence[Message]) -> list[dict[str, Any]]:
    chat: list[dict[str, Any]] = []
    for message in messages:
        item: dict[str, Any] = {"role": message.role, "content": message.text}
        if message.role == "tool":
            item["tool_call_id"] = message.tool_call_id
        if message.tool_calls:
            item["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        # Arguments that were not an object would make Groq refuse the history.
                        "arguments": json.dumps(
                            call.arguments if isinstance(call.arguments, dict) else {}
                        ),
                    },
                }
                for call in message.tool_calls
            ]
        chat.append(item)
    return chat


def _arguments(raw: Any) -> Any:
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw or "{}")
    except ValueError:
        return raw  # The tool's own validation turns this into a clear error for the model.


def parse_reply(body: dict[str, Any]) -> ModelReply:
    try:
        raw = body["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as error:
        raise ModelError("Groq sent a reply without a message") from error
    tool_calls = []
    for item in raw.get("tool_calls") or []:
        function = item.get("function") or {}
        tool_calls.append(
            ToolCall(
                id=str(item.get("id") or f"call_{uuid.uuid4().hex[:8]}"),
                name=str(function.get("name", "")),
                arguments=_arguments(function.get("arguments")),
            )
        )
    usage = body.get("usage") or {}
    return ModelReply(
        message=Message(
            role="assistant", text=str(raw.get("content") or ""), tool_calls=tool_calls
        ),
        usage=Usage(
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
        ),
    )


def _reasoning_options(model: str) -> dict[str, Any]:
    """Models take different settings. The hidden reasoning is not needed, so leave it out."""
    if model.startswith("openai/gpt-oss"):
        return {"include_reasoning": False, "reasoning_effort": "medium"}
    if model.startswith("qwen/"):
        return {"reasoning_format": "hidden"}
    return {}


class GroqModel:
    # The free plan allows 8,000 tokens a minute, and one request may not exceed that.
    # This leaves room for the tool descriptions and the reply.
    context_tokens = 4_500

    def __init__(
        self,
        model: str,
        api_key: str,
        on_wait: Callable[[float, str], None] | None = None,
        requests_per_minute: float = 10,
        **client_options: Any,
    ) -> None:
        self.name = f"groq:{model}"
        self._model = model
        self._client = JsonClient(
            BASE_URL,
            headers={"authorization": f"Bearer {api_key}"},
            on_wait=on_wait,
            requests_per_minute=requests_per_minute,
            **client_options,
        )

    def complete(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> ModelReply:
        payload = {
            "model": self._model,
            "messages": to_chat(messages),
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
            "max_completion_tokens": MAX_OUTPUT_TOKENS,
            **_reasoning_options(self._model),
        }
        return parse_reply(
            self._client.post(
                "/openai/v1/chat/completions", payload, reply_tokens=MAX_OUTPUT_TOKENS
            )
        )
