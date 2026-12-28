import json

import httpx
import pytest

from proofpatch.messages import Message
from proofpatch.models import build_model
from proofpatch.models.base import DailyQuotaError, ModelError
from proofpatch.models.gemini import GeminiModel
from proofpatch.models.http import MAX_ATTEMPTS
from proofpatch.models.ollama import OllamaModel
from proofpatch.tools import TOOLS

KEY = "AIza" + "k" * 35
OK = {
    "candidates": [
        {
            "content": {
                "role": "model",
                "parts": [
                    {"text": "thinking...", "thought": True},
                    {
                        "functionCall": {"id": "f1", "name": "read_file", "args": {"path": "a.py"}},
                        "thoughtSignature": "c2ln",
                    },
                ],
            }
        }
    ],
    "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 2, "thoughtsTokenCount": 3},
}


class Server:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, Exception):
            raise response
        return response


def gemini(server, waits=None):
    now = [0.0]

    def sleep(seconds):
        now[0] += seconds
        if waits is not None:
            waits.append(seconds)

    return GeminiModel(
        "gemini-test", KEY, transport=httpx.MockTransport(server), sleep=sleep,
        clock=lambda: now[0], requests_per_minute=6000,
    )  # fmt: skip


def ask(model, messages=None):
    return model.complete(messages or [Message(role="user", text="hi")], TOOLS)


def test_gemini_request_and_reply():
    server = Server(httpx.Response(200, json=OK))
    reply = ask(
        gemini(server), [Message(role="system", text="rules"), Message(role="user", text="hi")]
    )
    assert reply.message.text == ""
    assert reply.message.tool_calls[0].arguments == {"path": "a.py"}
    assert (reply.usage.input_tokens, reply.usage.output_tokens) == (7, 5)
    sent = json.loads(server.requests[0].content)
    assert sent["systemInstruction"]["parts"][0]["text"] == "rules"
    assert len(sent["contents"]) == 1
    assert len(sent["tools"][0]["functionDeclarations"]) == 4


def test_gemini_history_keeps_signatures_and_groups_results():
    server = Server(httpx.Response(200, json=OK))
    model = gemini(server)
    first = ask(model).message
    history = [
        Message(role="user", text="hi"), first,
        Message(role="tool", text="one", tool_call_id="f1", tool_name="read_file"),
        Message(role="tool", text="two", tool_call_id="local-9", tool_name="read_file"),
    ]  # fmt: skip
    ask(model, history)
    contents = json.loads(server.requests[1].content)["contents"]
    assert contents[1] == OK["candidates"][0]["content"]
    results = [part["functionResponse"] for part in contents[2]["parts"]]
    assert results[0]["id"] == "f1"
    assert "id" not in results[1]


def test_key_is_in_a_header_and_never_in_the_url_or_errors():
    server = Server(httpx.Response(400, json={"error": {"message": "bad"}}))
    with pytest.raises(ModelError) as caught:
        ask(gemini(server))
    assert server.requests[0].headers["x-goog-api-key"] == KEY
    assert KEY not in str(server.requests[0].url)
    assert KEY not in repr(caught.value) + repr(caught.value.__cause__)


def limited(delay="7s", quota="PerMinute"):
    return httpx.Response(
        429,
        json={"error": {"message": "slow down", "details": [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
             "violations": [{"quotaId": f"GenerateRequests{quota}PerProject"}]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay},
        ]}},
    )  # fmt: skip


def test_rate_limit_waits_as_asked_then_succeeds():
    waits = []
    server = Server(limited(), httpx.Response(200, json=OK))
    assert ask(gemini(server, waits)).message.tool_calls
    assert waits == [8.0]


def test_retries_are_limited_and_waits_are_capped():
    waits = []
    server = Server(limited("9999s"))
    with pytest.raises(ModelError, match="429"):
        ask(gemini(server, waits))
    assert len(server.requests) == MAX_ATTEMPTS
    assert waits == [65.0] * (MAX_ATTEMPTS - 1)


def test_daily_quota_stops_at_once():
    waits = []
    server = Server(limited(quota="PerDay"))
    with pytest.raises(DailyQuotaError):
        ask(gemini(server, waits))
    assert (len(server.requests), waits) == (1, [])


def test_server_and_network_problems_back_off():
    waits = []
    server = Server(httpx.Response(503), httpx.ReadTimeout("slow"), httpx.Response(200, json=OK))
    ask(gemini(server, waits))
    assert waits == [2.0, 4.0]


def test_client_errors_and_redirects_are_not_followed():
    for response in (
        httpx.Response(403),
        httpx.Response(302, headers={"location": "https://evil.test"}),
    ):
        server = Server(response)
        with pytest.raises(ModelError):
            ask(gemini(server))
        assert len(server.requests) == 1


def test_requests_are_spaced_out():
    waits, now = [], [0.0]

    def sleep(seconds):
        waits.append(seconds)
        now[0] += seconds

    model = GeminiModel(
        "m", KEY, requests_per_minute=10, sleep=sleep, clock=lambda: now[0],
        transport=httpx.MockTransport(Server(httpx.Response(200, json=OK))),
    )  # fmt: skip
    ask(model), ask(model)
    assert waits == [6.0]


def test_blocked_and_broken_replies():
    for body in ({}, {"promptFeedback": {"blockReason": "SAFETY"}}):
        with pytest.raises(ModelError, match="no answer"):
            ask(gemini(Server(httpx.Response(200, json=body))))
    with pytest.raises(ModelError, match="not JSON"):
        ask(gemini(Server(httpx.Response(200, text="<html>"))))


def test_ollama_request_and_reply():
    server = Server(
        httpx.Response(200, json={
            "message": {"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": "search", "arguments": {"text": "x"}}}]},
            "prompt_eval_count": 11, "eval_count": 4,
        })
    )  # fmt: skip
    model = OllamaModel("tiny", transport=httpx.MockTransport(server))
    history = [
        Message(role="user", text="hi"),
        Message(role="tool", text="out", tool_name="search", tool_call_id="1"),
    ]
    reply = ask(model, history)
    assert reply.message.tool_calls[0].name == "search"
    sent = json.loads(server.requests[0].content)
    assert sent["messages"][1] == {"role": "tool", "content": "out", "tool_name": "search"}
    assert sent["stream"] is False


def test_ollama_not_running():
    model = OllamaModel("tiny", transport=httpx.MockTransport(Server(httpx.ConnectError("no"))))
    with pytest.raises(ModelError, match="Ollama is not running"):
        ask(model)


@pytest.mark.parametrize("spec", ["gemini", "openai:gpt", "gemini:../../x"])
def test_bad_model_names(spec):
    with pytest.raises(ModelError):
        build_model(spec, gemini_key="k")


def test_gemini_needs_a_key():
    with pytest.raises(ModelError, match="GEMINI_API_KEY"):
        build_model("gemini:x")
