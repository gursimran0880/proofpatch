"""Real containers. Skipped when Docker or the image is missing, and never replaced by a fake.

CI sets PROOFPATCH_REQUIRE_DOCKER=1, which turns a skip into a failure.
"""

import os
import uuid

import pytest

from proofpatch.evidence import run_tests
from proofpatch.fixtests import run_fix
from proofpatch.models.fake import FakeModel, call, say
from proofpatch.sandbox import DockerSandbox, SandboxError, SandboxLimits
from proofpatch.session import SessionLog

from .helpers import BROKEN, tree, write_files

pytestmark = pytest.mark.docker


def sandbox(**limits):
    box = DockerSandbox(limits=SandboxLimits(**limits))
    box.check()
    return box


@pytest.fixture(scope="module", autouse=True)
def need_docker():
    try:
        sandbox()
    except SandboxError as error:
        if os.environ.get("PROOFPATCH_REQUIRE_DOCKER"):
            raise
        pytest.skip(str(error).splitlines()[0])


def python(box, workspace, code):
    return box.run(workspace, ["python", "-c", code])


def test_no_network(tmp_path):
    code = "import socket; socket.create_connection(('1.1.1.1', 53), timeout=5)"
    result = python(sandbox(), tmp_path, code)
    assert result.exit_code != 0
    assert "unreachable" in result.output


def test_no_keys_no_root_no_capabilities(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "canary-value-1234")
    code = (
        "import os; print(dict(os.environ), os.getuid()); print(open('/proc/self/status').read())"
    )
    result = python(sandbox(), tmp_path, code)
    assert result.exit_code == 0
    assert "canary-value-1234" not in result.output and "GROQ" not in result.output
    assert "10001" in result.output
    assert "CapEff:\t0000000000000000" in result.output
    assert "NoNewPrivs:\t1" in result.output


def test_writes_never_reach_the_host(tmp_path):
    write_files(tmp_path, BROKEN)
    before = tree(tmp_path)
    ok = python(
        sandbox(), tmp_path, "open('calc.py','w').write('x'); open('new','w'); print('wrote')"
    )
    assert "wrote" in ok.output
    for path in ("/calc.py", "/etc/passwd", "/usr/x"):
        assert python(sandbox(), tmp_path, f"open('{path}', 'w')").exit_code != 0
    assert tree(tmp_path) == before


def test_time_limit_and_no_container_left(tmp_path, monkeypatch):
    box = sandbox(seconds=3)
    # A known name, so containers from tests running at the same time do not count.
    mine = uuid.uuid4()
    monkeypatch.setattr("proofpatch.sandbox.uuid.uuid4", lambda: mine)
    result = python(box, tmp_path, "import time; print('started', flush=True); time.sleep(60)")
    assert result.timed_out
    assert result.seconds < 20
    assert "started" in result.output
    left = box._client("ps", "-aq", "--filter", f"name=proofpatch-{mine.hex[:12]}").stdout
    assert left.strip() == ""


def test_memory_limit(tmp_path):
    result = python(sandbox(memory="64m"), tmp_path, "x = bytearray(300_000_000); print('got it')")
    assert result.exit_code != 0
    assert "got it" not in result.output
    assert "memory limit" in result.output


def test_process_and_disk_limits(tmp_path):
    fork = "import subprocess\nfor _ in range(50): subprocess.Popen(['sleep','2'])\nprint('all started')"
    result = python(sandbox(processes=20), tmp_path, fork)
    assert result.exit_code != 0 and "BlockingIOError" in result.output
    fill = "open('big','wb').write(b'0' * 200_000_000); print('stored')"
    result = python(sandbox(), tmp_path, fill)
    assert result.exit_code != 0 and "No space left on device" in result.output


def test_arguments_are_not_parsed_by_a_shell(tmp_path):
    result = sandbox().run(
        tmp_path, ["python", "-c", "import sys; print(sys.argv[1:])", "$(id)", "a;b"]
    )
    assert "['$(id)', 'a;b']" in result.output


def test_full_fix_in_real_containers(tmp_path):
    project = write_files(tmp_path / "project", BROKEN)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    model = FakeModel(
        [call("edit_file", path="calc.py", old_text="a - b", new_text="a + b"),
         call("run_command", command="python -m pytest -q"), say("CAUSE: x\nFIX: y")]
    )  # fmt: skip
    report, _ = run_fix(project, model, sandbox(), run_dir, SessionLog(None))
    assert report.status == "fixed"
    assert "exit code 0" in model.seen[2][-1].text


def test_the_project_arrives_complete_and_stdin_is_closed(tmp_path):
    write_files(tmp_path, {"a b/ü.txt": "hé\n", "big.txt": "x" * 3_000_000})
    code = "import sys, os; print(open('a b/ü.txt').read(), os.path.getsize('big.txt'), repr(sys.stdin.read()))"
    result = python(sandbox(), tmp_path, code)
    assert "hé" in result.output and "3000000 ''" in result.output


def test_a_project_that_does_not_fit_is_explained(tmp_path):
    (tmp_path / "big.bin").write_bytes(b"0" * 30_000_000)
    result = sandbox(disk="8m").run(tmp_path, ["ls"])
    assert result.exit_code == 96
    assert "does not fit" in result.output


def test_early_exit_is_not_a_pass(tmp_path):
    write_files(tmp_path, {**BROKEN, "calc.py": "import os\nos._exit(0)\n"})
    result = run_tests(sandbox(), tmp_path)
    assert (result.exit_code, result.complete, result.green) == (0, False, False)
