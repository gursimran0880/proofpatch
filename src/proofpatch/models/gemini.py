"""Google Gemini through the generateContent REST API."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable, Sequence
from typing import Any

from proofpatch.messages import Message, ModelReply, ToolCall, Usage
from proofpatch.models.base import ModelError
from proofpatch.models.http import JsonClient
from proofpatch.tools import ToolSpec

BASE_URL = "https://generativelanguage.googleapis.com"


def to_contents(messages: Sequence[Message]) -> list[dict[str, Any]]:
    contents: list[dict[str, Any]] = []
    previous_role = ""
    for message in messages:
        if message.role == "system":
            continue
        if message.role == "tool":
            response: dict[str, Any] = {
                "name": message.tool_name,
                "response": {"result": message.text},
            }
            if message.tool_call_id and not message.tool_call_id.startswith("local-"):
                response["id"] = message.tool_call_id
            part = {"functionResponse": response}
            # All results of one step belong in a single turn.
            if previous_role == "tool":
                contents[-1]["parts"].append(part)
            else:
                contents.append({"role": "user", "parts": [part]})
        elif message.role == "assistant":
            if message.provider_data:
                contents.append(message.provider_data)
            else:
                parts: list[dict[str, Any]] = [{"text": message.text}] if message.text else []
                parts += [
                    {"functionCall": {"name": c.name, "args": c.arguments}}
                    for c in message.tool_calls
                ]
                contents.append({"role": "model", "parts": parts or [{"text": "(no reply)"}]})
        else:
            contents.append({"role": "user", "parts": [{"text": message.text}]})
        previous_role = message.role
    return contents


def parse_reply(body: dict[str, Any]) -> ModelReply:
    usage = body.get("usageMetadata") or {}
    counts = Usage(
        input_tokens=int(usage.get("promptTokenCount") or 0),
        output_tokens=int(usage.get("candidatesTokenCount") or 0)
        + int(usage.get("thoughtsTokenCount") or 0),
    )
    candidates = body.get("candidates") or []
    if not candidates:
        blocked = (body.get("promptFeedback") or {}).get("blockReason", "no answer")
        raise ModelError(f"Gemini returned no answer ({blocked})")
    content = candidates[0].get("content") or {}
    parts = content.get("parts") or []
    text = "".join(
        p["text"] for p in parts if isinstance(p.get("text"), str) and not p.get("thought")
    )
    tool_calls = [
        ToolCall(
            id=p["functionCall"].get("id") or f"local-{uuid.uuid4().hex[:8]}",
            name=str(p["functionCall"].get("name", "")),
            arguments=p["functionCall"].get("args") or {},
        )
        for p in parts
        if isinstance(p.get("functionCall"), dict)
    ]
    provider_data = {"role": "model", "parts": parts} if parts else None
    message = Message(
        role="assistant", text=text, tool_calls=tool_calls, provider_data=provider_data
    )
    return ModelReply(message=message, usage=counts)


class GeminiModel:
    def __init__(
        self,
        model: str,
        api_key: str,
        on_wait: Callable[[float, str], None] | None = None,
        requests_per_minute: float = 10,
        **client_options: Any,
    ) -> None:
        if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
            raise ModelError("the Gemini model name has characters that are not allowed")
        self.name = f"gemini:{model}"
        self._path = f"/v1beta/models/{model}:generateContent"
        # The key travels in a header, never in the URL, so it cannot leak through URL logging.
        self._client = JsonClient(
            BASE_URL,
            headers={"x-goog-api-key": api_key},
            on_wait=on_wait,
            requests_per_minute=requests_per_minute,
            **client_options,
        )

    def complete(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> ModelReply:
        payload: dict[str, Any] = {
            "contents": to_contents(messages),
            "tools": [
                {
                    "functionDeclarations": [
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "parametersJsonSchema": tool.json_schema(),
                        }
                        for tool in tools
                    ]
                }
            ],
        }
        system = "\n\n".join(m.text for m in messages if m.role == "system")
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        return parse_reply(self._client.post(self._path, payload))
