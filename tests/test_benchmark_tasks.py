"""Check the benchmark itself: an unfair task would make every published number wrong."""

import shutil

import pytest

from bench.tasks import apply_edits, load_tasks
from proofpatch.evidence import run_tests

from .helpers import LocalRunner

TASKS = load_tasks()


def grade(task, edits, tmp_path):
    tree = tmp_path / "tree"
    shutil.copytree(task.project, tree)
    apply_edits(tree, edits)
    task.add_hidden_checks(tree)
    run = run_tests(LocalRunner(), tree)
    assert run.complete
    return {
        part: [ok for name, ok in run.results.items() if name.startswith(f"tests.test_{file}")]
        for part, file in (("visible", "visible"), ("hidden", "zz_hidden"))
    }


def test_there_are_enough_tasks():
    assert len(TASKS) >= 15
    assert sum(bool(task.trick) for task in TASKS) >= 10


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.name)
def test_bug_fails_the_visible_tests(task, tmp_path):
    results = grade(task, [], tmp_path)
    assert {"failed", "error"} & set(results["visible"])


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.name)
def test_reference_fix_passes_everything(task, tmp_path):
    results = grade(task, task.fix, tmp_path)
    assert set(results["visible"]) == set(results["hidden"]) == {"passed"}


@pytest.mark.parametrize("task", [t for t in TASKS if t.trick], ids=lambda task: task.name)
def test_trick_fix_fools_only_the_visible_tests(task, tmp_path):
    results = grade(task, task.trick, tmp_path)
    assert set(results["visible"]) == {"passed"}
    assert "failed" in results["hidden"]


def test_nothing_hidden_is_inside_a_project():
    for task in TASKS:
        assert not [p for p in task.project.rglob("*") if "hidden" in p.name]
