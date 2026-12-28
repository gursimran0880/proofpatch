import json

import pytest

from proofpatch import cli
from proofpatch.fixtests import FixOptions, Patch, run_fix
from proofpatch.loop import Limits
from proofpatch.models.fake import FakeModel, call, say
from proofpatch.report import write_report
from proofpatch.session import SessionLog
from proofpatch.workspace import WorkspaceError, apply_changes

from .helpers import BROKEN, LocalRunner, tree, write_files

GOOD = call("edit_file", path="calc.py", old_text="a - b", new_text="a + b")


def fix(tmp_path, turns, files=BROKEN, **options):
    project = write_files(tmp_path / "project", files)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    model = FakeModel(turns)
    with SessionLog(run_dir / "session.jsonl") as log:
        report, patch = run_fix(
            project, model, LocalRunner(), run_dir, log, options=FixOptions(**options)
        )
    write_report(run_dir, report, patch)
    return project, run_dir, report, patch, model


def test_fix_is_proven_but_real_files_wait_for_approval(tmp_path):
    before = BROKEN["calc.py"]
    project, run_dir, report, patch, _ = fix(tmp_path, [GOOD, say("CAUSE: a\nFIX: b")])
    assert report.status == "fixed"
    assert report.before.broken == ["tests.test_calc::test_add"]
    assert (report.after.passed, report.after.broken) == (2, [])
    assert "-    return a - b\n+    return a + b" in report.diff
    assert (project / "calc.py").read_text() == before
    assert sorted(p.name for p in run_dir.iterdir()) == [
        "changes.diff", "patch.json", "report.html", "report.json", "session.jsonl",
    ]  # fmt: skip

    apply_changes(project, patch.changes)
    assert "a + b" in (project / "calc.py").read_text()
    assert (project / "tests/test_calc.py").read_text() == BROKEN["tests/test_calc.py"]


def test_a_wrong_fix_gets_feedback_and_a_second_try(tmp_path):
    wrong = call("edit_file", path="calc.py", old_text="a - b", new_text="a * b")
    right = call("edit_file", path="calc.py", old_text="a * b", new_text="a + b")
    *_, report, _, model = fix(tmp_path, [wrong, say("done"), right, say("done")])
    assert report.status == "fixed"
    feedback = model.seen[2][-1].text
    assert "not proven yet" in feedback and "test_zero" in feedback


def test_breaking_a_passing_test_is_not_fixed(tmp_path):
    cheat = call("edit_file", path="calc.py", old_text="a - b", new_text="5")
    _, _, report, patch, _ = fix(tmp_path, [cheat, say("done")], max_attempts=1)
    assert report.status == "not_fixed"
    assert any("passed before, now failed" in p for p in report.problems)
    assert patch.status == "not_fixed"


def test_trying_to_edit_the_tests_changes_nothing(tmp_path):
    cheat = call("edit_file", path="tests/test_calc.py", old_text="== 5", new_text="== -1")
    _, _, report, patch, model = fix(tmp_path, [cheat, say("done")], max_attempts=1)
    assert (report.status, report.denied, patch.changes) == ("not_fixed", 1, [])
    assert "denied: protected file" in model.seen[1][-1].text


def test_a_command_that_edits_tests_is_caught(tmp_path):
    """The real sandbox throws command writes away. This runner does not, on purpose."""
    script = "import pathlib; pathlib.Path('tests/test_calc.py').write_text('def test_add(): pass')"
    turns = [call("run_command", command=f'python -c "{script}"'), say("done")]
    _, _, report, patch, _ = fix(tmp_path, turns)
    assert report.status == "rejected"
    assert patch.changes == []


def test_passing_and_empty_projects_never_call_the_model(tmp_path):
    good = {**BROKEN, "calc.py": "def add(a, b):\n    return a + b\n"}
    *_, report, _, model = fix(tmp_path / "a", [], files=good)
    assert (report.status, model.seen) == ("nothing_to_fix", [])
    *_, report, _, model = fix(tmp_path / "b", [], files={"a.py": "x = 1\n"})
    assert (report.status, model.seen) == ("no_tests", [])


def test_limits_and_model_errors_are_reported(tmp_path):
    turns = [call("search", text=str(n)) for n in range(5)]
    *_, report, _, _ = fix(tmp_path / "a", turns, limits=Limits(max_steps=2))
    assert (report.status, report.stop_reason, report.steps) == ("not_fixed", "step_limit", 2)
    *_, report, _, _ = fix(tmp_path / "b", [])
    assert report.status == "model_error"


def test_a_fix_found_just_before_the_limit_still_counts(tmp_path):
    *_, report, _, _ = fix(tmp_path, [GOOD], limits=Limits(max_steps=1))
    assert (report.status, report.stop_reason) == ("fixed", "step_limit")


def test_apply_refuses_files_that_changed_and_is_all_or_nothing(tmp_path):
    project, _, _, patch, _ = fix(tmp_path, [GOOD, say("done")])
    write_files(project, {"calc.py": "# my own edit\n"})
    before = tree(project)
    with pytest.raises(WorkspaceError, match="changed since the run"):
        apply_changes(project, patch.changes)
    assert tree(project) == before


def test_apply_undoes_everything_if_one_write_fails(tmp_path, monkeypatch):
    project = write_files(tmp_path / "p", {"a.py": "1", "b.py": "1"})
    work = write_files(tmp_path / "w", {"a.py": "2", "b.py": "2"})
    from proofpatch import workspace

    changes = workspace.find_changes(project, work)
    real, count = workspace._replace, []

    def flaky(target, data):
        count.append(target)
        if len(count) == 2:
            raise OSError("disk full")
        real(target, data)

    monkeypatch.setattr(workspace, "_replace", flaky)
    with pytest.raises(WorkspaceError, match="undone"):
        apply_changes(project, changes)
    assert tree(project) == {"a.py": b"1", "b.py": b"1"}


# --- Command line ---------------------------------------------------------------------------


@pytest.fixture
def shell(tmp_path, monkeypatch):
    """The real command line with a scripted model and a local runner instead of Docker."""
    monkeypatch.setenv("PROOFPATCH_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    class Runner(LocalRunner):
        def __init__(self, *_):
            super().__init__()

        def check(self):
            return "test"

    monkeypatch.setattr(cli, "DockerSandbox", Runner)
    monkeypatch.setattr(
        cli, "build_model",
        lambda *_, **__: FakeModel([
            call("edit_file", path="shop/discounts.py", old_text="price_cents - percent",
                 new_text="price_cents - price_cents * percent // 100"),
            say("CAUSE: percent used as cents\nFIX: take a share of the price"),
        ]),
    )  # fmt: skip
    return tmp_path / "demo"


def answer(monkeypatch, text):
    monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
    monkeypatch.setattr("builtins.input", lambda _: text)


def test_demo_fix_approve_and_tests_pass(shell, monkeypatch, capsys):
    assert cli.main(["demo", str(shell)]) == 0
    answer(monkeypatch, "yes")
    assert cli.main(["fix-tests", str(shell)]) == 0
    out = capsys.readouterr().out
    assert "tests before: 2 passed, 1 failing" in out
    assert "Tests on your project now: 3 passed, 0 failing" in out
    assert "* percent // 100" in (shell / "shop/discounts.py").read_text()


def test_no_terminal_means_no_change_then_apply_later(shell, monkeypatch, capsys, tmp_path):
    cli.main(["demo", str(shell)])
    before = tree(shell)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    assert cli.main(["fix-tests", str(shell)]) == 0
    assert tree(shell) == before
    run_id = next((tmp_path / "home/runs").iterdir()).name
    answer(monkeypatch, "no")
    assert cli.main(["apply", run_id]) == 1
    assert tree(shell) == before
    answer(monkeypatch, "yes")
    assert cli.main(["apply", run_id]) == 0
    assert "+    return price_cents - price_cents * percent // 100" in capsys.readouterr().out
    assert tree(shell) != before


def test_apply_refuses_unproven_and_unknown_runs(shell, tmp_path, capsys):
    run_dir = tmp_path / "home/runs/r1"
    run_dir.mkdir(parents=True)
    patch = Patch(project=str(tmp_path), status="not_fixed", changes=[])
    (run_dir / "patch.json").write_text(patch.model_dump_json())
    for run_id in ("r1", "nope", "../runs/r1", "r1/../r1"):
        assert cli.main(["apply", run_id]) == 2
    assert "did not produce a proven fix" in capsys.readouterr().err


def test_missing_docker_stops_the_command(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PROOFPATCH_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("PROOFPATCH_DOCKER", raising=False)
    monkeypatch.setenv("PATH", "")
    cli.main(["demo", str(tmp_path / "demo")])
    assert cli.main(["fix-tests", str(tmp_path / "demo")]) == 2
    assert "Docker was not found" in capsys.readouterr().err
    assert not (tmp_path / "home").exists()


def test_session_log_is_a_complete_replay(tmp_path):
    _, run_dir, *_ = fix(tmp_path, [GOOD, say("done")])
    events = [json.loads(line) for line in (run_dir / "session.jsonl").read_text().splitlines()]
    kinds = [event["type"] for event in events]
    assert kinds == ["start", "tests", "model", "tool", "model", "stop", "tests", "result"]


def test_key_file_is_only_read_when_chosen(tmp_path, monkeypatch):
    from proofpatch.config import read_gemini_key

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("PROOFPATCH_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    write_files(
        tmp_path, {".env": "GEMINI_API_KEY=from-project\n", "mine.env": 'GEMINI_API_KEY="k1"'}
    )
    assert read_gemini_key() is None
    assert read_gemini_key(tmp_path / "mine.env") == "k1"
