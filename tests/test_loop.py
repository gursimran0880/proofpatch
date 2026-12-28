import pytest

from proofpatch.loop import AgentLoop, Limits
from proofpatch.messages import Message
from proofpatch.models.base import BadToolCallError, ModelError
from proofpatch.models.fake import FakeModel, call, calls, say
from proofpatch.permissions import Policy
from proofpatch.session import SessionLog
from proofpatch.tools import Toolbox

from .helpers import BROKEN, RecordingRunner, write_files


def make_loop(tmp_path, turns, **options):
    write_files(tmp_path, BROKEN)
    runner, events = RecordingRunner(), []
    loop = AgentLoop(
        FakeModel(turns), Toolbox(tmp_path, runner), options.pop("policy", Policy()),
        SessionLog(None, listener=events.append), **options,
    )  # fmt: skip
    return loop, runner, events


def start():
    return [Message(role="user", text="fix it")]


def test_reads_edits_runs_and_finishes(tmp_path):
    loop, runner, _ = make_loop(
        tmp_path,
        [
            call("read_file", path="calc.py"),
            call("edit_file", path="calc.py", old_text="a - b", new_text="a + b"),
            call("run_command", command="python -m pytest -q"),
            say("CAUSE: minus\nFIX: plus"),
        ],
    )
    messages = start()
    result = loop.run(messages)
    assert result.stop_reason == "finished"
    assert result.text.startswith("CAUSE")
    assert (tmp_path / "calc.py").read_text() == "def add(a, b):\n    return a + b\n"
    assert runner.commands == [["python", "-m", "pytest", "-q"]]
    assert loop.steps == 4
    assert loop.usage.input_tokens == 40


def test_every_call_gets_exactly_one_answer(tmp_path):
    loop, _, _ = make_loop(
        tmp_path,
        [calls(*[("read_file", {"path": "calc.py"})] * 10), say("done")],
        limits=Limits(max_calls_per_step=3),
    )
    messages = start()
    loop.run(messages)
    answers = [m for m in messages if m.role == "tool"]
    assert [m.tool_call_id for m in answers] == [f"call-{i}" for i in range(10)]
    assert sum("skipped" in m.text for m in answers) == 7


@pytest.mark.parametrize(
    ("name", "arguments", "expected"),
    [
        ("launch_missiles", {}, "unknown tool"),
        ("read_file", {}, "path: Field required"),
        ("read_file", {"path": ["a"]}, "valid string"),
        ("read_file", {"path": "calc.py", "sudo": True}, "Extra inputs"),
        ("read_file", "calc.py", "bad arguments"),
        ("read_file", None, "bad arguments"),
    ],
)
def test_bad_calls_come_back_as_errors(tmp_path, name, arguments, expected):
    loop, runner, _ = make_loop(tmp_path, [calls((name, arguments)), say("ok")])
    messages = start()
    assert loop.run(messages).stop_reason == "finished"
    assert expected in messages[2].text
    assert runner.commands == []


def test_step_limit_covers_several_runs(tmp_path):
    turns = [call("search", text=str(n)) for n in range(9)]
    loop, _, _ = make_loop(tmp_path, turns, limits=Limits(max_steps=3))
    assert loop.run(start()).stop_reason == "step_limit"
    assert loop.run(start()).stop_reason == "step_limit"
    assert loop.steps == 3


def test_time_limit(tmp_path):
    now = iter([0, 1, 99])
    loop, _, _ = make_loop(
        tmp_path, [call("search", text="a")] * 5, limits=Limits(max_seconds=10),
        clock=lambda: next(now),
    )  # fmt: skip
    assert loop.run(start()).stop_reason == "time_limit"
    assert loop.steps == 1


def test_repeating_the_same_action_stops(tmp_path):
    loop, _, _ = make_loop(tmp_path, [call("search", text="a")] * 9, limits=Limits(max_repeats=4))
    assert loop.run(start()).stop_reason == "stuck"
    assert loop.steps == 4


def test_empty_replies_are_nudged_then_stopped(tmp_path):
    loop, _, _ = make_loop(tmp_path, [say(""), say(" "), say("")])
    assert loop.run(start()).stop_reason == "stuck"


def test_model_error_stops_cleanly(tmp_path):
    loop, _, _ = make_loop(tmp_path, [ModelError("server is down")])
    result = loop.run(start())
    assert (result.stop_reason, result.error) == ("model_error", "server is down")


def test_malformed_calls_are_retried_a_limited_number_of_times(tmp_path):
    bad = BadToolCallError("bad json")
    loop, _, _ = make_loop(tmp_path, [bad, call("read_file", path="calc.py"), say("done")])
    messages = start()
    assert loop.run(messages).stop_reason == "finished"
    assert "malformed" in messages[1].text
    loop, _, _ = make_loop(tmp_path, [bad] * 5)
    assert loop.run(start()).stop_reason == "stuck"
    assert loop.steps == 3


def test_context_follows_the_smaller_limit(tmp_path):
    loop, _, _ = make_loop(tmp_path, [call("read_file", path="calc.py")] * 3 + [say("ok")])
    loop.model.context_tokens = 40
    loop.run(start())
    assert len(loop.model.seen[3]) < 7


def test_ask_uses_the_approver_and_no_answer_means_no(tmp_path):
    turns = [call("run_command", command="make all"), say("ok")]
    loop, runner, events = make_loop(tmp_path, turns)
    loop.run(start())
    assert runner.commands == []
    assert [e["decision"] for e in events if e["type"] == "tool"] == ["ask:refused"]

    loop, runner, events = make_loop(tmp_path, turns, approver=lambda *_: True)
    loop.run(start())
    assert runner.commands == [["make", "all"]]
    assert [e["decision"] for e in events if e["type"] == "tool"] == ["ask:approved"]
