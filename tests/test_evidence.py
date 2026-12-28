import pytest

from proofpatch.evidence import TestRun, judge, parse_report, run_tests

from .helpers import BROKEN, LocalRunner, write_files


def run(results, exit_code=0, **fields):
    return TestRun(exit_code=exit_code, seconds=1, complete=True, results=results, **fields)


BEFORE = run({"t::a": "failed", "t::b": "passed"}, exit_code=1)


def test_a_real_fix_has_no_problems():
    assert judge(BEFORE, run({"t::a": "passed", "t::b": "passed"})) == []


@pytest.mark.parametrize(
    ("after", "expected"),
    [
        (run({"t::a": "failed", "t::b": "passed"}, 1), "was failed, now failed"),
        (run({"t::a": "skipped", "t::b": "passed"}), "now skipped"),
        (run({"t::b": "passed"}), "now missing"),
        (run({"t::a": "passed", "t::b": "failed"}, 1), "passed before, now failed"),
        (run({"t::a": "passed"}), "passed before, now missing"),
        (run({"t::a": "passed", "t::b": "passed", "t::c": "error"}, 1), "new failure"),
        (run({"t::a": "passed", "t::b": "passed"}, 3), "exit code 3"),
        (TestRun(exit_code=0, seconds=1), "without a report"),
        (run({}, timed_out=True), "out of time"),
    ],
)
def test_anything_less_is_not_a_fix(after, expected):
    assert expected in "\n".join(judge(BEFORE, after))


def test_a_file_that_failed_to_load_is_judged_by_its_tests():
    before = run({"tests.test_a": "error"}, 2)
    assert judge(before, run({"tests.test_a::x": "passed", "tests.test_a.Test::y": "passed"})) == []
    assert judge(before, run({"tests.test_ab::x": "passed"}))
    assert judge(before, run({"tests.test_a::x": "failed"}, 1))


def test_hostile_or_broken_xml_is_no_evidence():
    assert parse_report(b'<!DOCTYPE x [<!ENTITY a "b">]><testsuites/>') is None
    assert parse_report(b"<testsuites><testcase") is None


def test_real_pytest_results(tmp_path):
    write_files(tmp_path, BROKEN)
    result = run_tests(LocalRunner(), tmp_path)
    assert result.complete
    assert result.results == {
        "tests.test_calc::test_add": "failed",
        "tests.test_calc::test_zero": "passed",
    }
    assert "assert -1 == 5" in result.output
    assert "proofpatch-" not in result.output


def test_real_collection_error_does_not_hide_other_files(tmp_path):
    write_files(tmp_path, {**BROKEN, "tests/test_bad.py": "import nothing_here\n"})
    result = run_tests(LocalRunner(), tmp_path)
    assert result.results["tests.test_bad"] == "error"
    assert result.results["tests.test_calc::test_zero"] == "passed"


def test_exiting_early_with_code_zero_is_not_a_pass(tmp_path):
    write_files(tmp_path, {**BROKEN, "calc.py": "import os\nos._exit(0)\n"})
    result = run_tests(LocalRunner(), tmp_path)
    assert result.exit_code == 0
    assert not result.green
    assert "without a report" in judge(BEFORE, result)[0]
