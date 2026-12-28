from proofpatch.context import STUB, estimate_tokens, trim
from proofpatch.messages import Message, ToolCall


def conversation(rounds, size=4000):
    messages = [Message(role="system", text="rules"), Message(role="user", text="task")]
    for n in range(rounds):
        messages.append(
            Message(role="assistant", tool_calls=[ToolCall(id=str(n), name="search", arguments={})])
        )
        messages.append(
            Message(role="tool", text="x" * size, tool_call_id=str(n), tool_name="search")
        )
    return messages


def paired(messages):
    calls = [c.id for m in messages for c in m.tool_calls]
    return calls == [m.tool_call_id for m in messages if m.role == "tool"]


def test_short_conversations_are_untouched():
    messages = conversation(2)
    assert trim(messages, 10_000) == messages


def test_old_results_go_first_and_input_is_not_changed():
    messages = conversation(8)
    trimmed = trim(messages, 5_000)
    assert estimate_tokens(trimmed) <= 5_000
    assert trimmed[3].text == STUB
    assert trimmed[-1].text == "x" * 4000
    assert len(trimmed) == len(messages)
    assert messages[3].text == "x" * 4000


def test_whole_rounds_are_dropped_only_together():
    trimmed = trim(conversation(400, size=40), 1_000)
    assert estimate_tokens(trimmed) <= 1_000
    assert paired(trimmed)
    assert trimmed[0].text == "rules"
    assert trimmed[1].text.startswith("task")
    assert "Earlier steps were removed" in trimmed[1].text


def test_the_latest_round_always_survives():
    trimmed = trim(conversation(5), 10)
    assert trimmed[-1].text == "x" * 4000
    assert paired(trimmed)
