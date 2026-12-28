import json

import httpx
import pytest

from proofpatch.messages import Message, ToolCall
from proofpatch.models import build_model
from proofpatch.models.base import BadToolCallError, DailyQuotaError, ModelError
from proofpatch.models.groq import GroqModel
from proofpatch.models.http import MAX_ATTEMPTS
from proofpatch.models.ollama import OllamaModel
from proofpatch.tools import TOOLS

KEY = "gsk_" + "k" * 48


def reply(arguments='{"path": "a.py"}', **headers):
    body = {
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {"id": "call_1", "type": "function",
                         "function": {"name": "read_file", "arguments": arguments}}
                    ],
                },
            }
        ],
        "usage": {"prompt_tokens": 7, "completion_tokens": 5},
    }  # fmt: skip
    return httpx.Response(200, json=body, headers=headers)


def error(status, message="no", headers=None, **extra):
    return httpx.Response(status, json={"error": {"message": message, **extra}}, headers=headers)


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

    def sent(self, index=0):
        return json.loads(self.requests[index].content)


def groq(server, waits=None, model="openai/gpt-oss-120b", requests_per_minute=6000):
    now = [0.0]

    def sleep(seconds):
        now[0] += seconds
        if waits is not None:
            waits.append(round(seconds, 2))

    return GroqModel(
        model, KEY, transport=httpx.MockTransport(server), sleep=sleep,
        clock=lambda: now[0], requests_per_minute=requests_per_minute,
    )  # fmt: skip


def ask(model, messages=None):
    return model.complete(messages or [Message(role="user", text="hi")], TOOLS)


def test_groq_request_and_reply():
    server = Server(reply())
    answer = ask(
        groq(server), [Message(role="system", text="rules"), Message(role="user", text="hi")]
    )
    assert answer.message.tool_calls[0].arguments == {"path": "a.py"}
    assert (answer.usage.input_tokens, answer.usage.output_tokens) == (7, 5)
    sent = server.sent()
    assert str(server.requests[0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert sent["model"] == "openai/gpt-oss-120b"
    assert [m["role"] for m in sent["messages"]] == ["system", "user"]
    assert len(sent["tools"]) == 4
    assert sent["include_reasoning"] is False


def test_groq_history_keeps_calls_and_results_together():
    server = Server(reply())
    model = groq(server)
    first = ask(model).message
    result = Message(role="tool", text="one", tool_call_id="call_1", tool_name="read_file")
    ask(model, [Message(role="user", text="hi"), first, result])
    _, call, answer = server.sent(1)["messages"]
    assert call["tool_calls"][0]["id"] == answer["tool_call_id"] == "call_1"
    assert json.loads(call["tool_calls"][0]["function"]["arguments"]) == {"path": "a.py"}


def test_arguments_that_are_not_an_object_are_passed_on_but_never_sent_back():
    server = Server(reply(arguments="{oops"))
    model = groq(server)
    message = ask(model).message
    assert message.tool_calls[0].arguments == "{oops"
    odd = Message(role="assistant", tool_calls=[ToolCall(id="1", name="x", arguments="{oops")])
    ask(model, [odd])
    assert server.sent(1)["messages"][0]["tool_calls"][0]["function"]["arguments"] == "{}"


def test_reasoning_settings_match_the_model():
    server = Server(reply())
    ask(groq(server, model="qwen/qwen3.8-27b"))
    assert server.sent()["reasoning_format"] == "hidden"
    assert "include_reasoning" not in server.sent()


def test_key_is_in_a_header_and_never_in_the_url_body_or_errors():
    server = Server(error(400))
    with pytest.raises(ModelError) as caught:
        ask(groq(server))
    request = server.requests[0]
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert KEY not in str(request.url) + request.content.decode()
    assert KEY not in repr(caught.value) + repr(caught.value.__cause__)


def test_rate_limit_waits_as_asked_then_succeeds():
    waits = []
    ask(groq(Server(error(429, headers={"retry-after": "7"}), reply()), waits))
    assert waits == [8.0]


def test_retries_are_limited():
    waits = []
    server = Server(error(429, headers={"retry-after": "60"}))
    with pytest.raises(ModelError, match="429"):
        ask(groq(server, waits))
    assert len(server.requests) == MAX_ATTEMPTS
    assert waits == [61.0] * (MAX_ATTEMPTS - 1)


@pytest.mark.parametrize(
    "response",
    [
        error(
            429, "Rate limit reached on tokens per day (TPD): Limit 200000", {"retry-after": "9"}
        ),
        error(429, "Rate limit reached on requests per day (RPD)"),
        error(429, "slow down", {"retry-after": "1200"}),
    ],
)
def test_daily_quota_stops_at_once(response):
    waits = []
    server = Server(response)
    with pytest.raises(DailyQuotaError, match="daily quota"):
        ask(groq(server, waits))
    assert (len(server.requests), waits) == (1, [])


def test_waits_for_the_token_budget_instead_of_being_refused():
    waits = []
    headers = {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "0"}
    server = Server(reply(**headers))
    model = groq(server, waits)
    ask(model)
    assert waits == []
    ask(model)
    needed = len(json.dumps(server.sent(1))) / 4 + 2500
    assert waits == [pytest.approx(needed * 60 / 8000, abs=0.5)]


def test_enough_budget_means_no_wait():
    waits = []
    headers = {"x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "7900"}
    model = groq(Server(reply(**headers)), waits)
    ask(model), ask(model)
    assert [w for w in waits if w >= 1] == []


def test_malformed_tool_call_is_its_own_error():
    server = Server(error(400, "Invalid tool call", failed_generation={"reason": "bad json"}))
    with pytest.raises(BadToolCallError):
        ask(groq(server))
    assert len(server.requests) == 1


def test_server_and_network_problems_back_off():
    waits = []
    ask(groq(Server(httpx.Response(503), httpx.ReadTimeout("slow"), reply()), waits))
    assert waits == [2.0, 4.0]


def test_client_errors_and_redirects_are_not_followed():
    for response in (error(401), httpx.Response(302, headers={"location": "https://evil.test"})):
        server = Server(response)
        with pytest.raises(ModelError):
            ask(groq(server))
        assert len(server.requests) == 1


def test_requests_are_spaced_out():
    waits = []
    model = groq(Server(reply()), waits, requests_per_minute=10)
    ask(model), ask(model)
    assert waits == [6.0]


def test_broken_replies():
    with pytest.raises(ModelError, match="without a message"):
        ask(groq(Server(httpx.Response(200, json={"choices": []}))))
    with pytest.raises(ModelError, match="not JSON"):
        ask(groq(Server(httpx.Response(200, text="<html>"))))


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
    answer = ask(model, history)
    assert answer.message.tool_calls[0].name == "search"
    assert server.sent()["messages"][1] == {"role": "tool", "content": "out", "tool_name": "search"}
    assert server.sent()["stream"] is False


def test_ollama_not_running():
    model = OllamaModel("tiny", transport=httpx.MockTransport(Server(httpx.ConnectError("no"))))
    with pytest.raises(ModelError, match="Ollama is not running"):
        ask(model)


@pytest.mark.parametrize("spec", ["groq", "openai:gpt"])
def test_bad_model_names(spec):
    with pytest.raises(ModelError):
        build_model(spec, groq_key="k")


def test_groq_needs_a_key():
    with pytest.raises(ModelError, match="GROQ_API_KEY"):
        build_model("groq:x")
