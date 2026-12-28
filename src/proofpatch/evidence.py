"""Run a project's tests and decide, from per-test results, whether a fix is real."""

from __future__ import annotations

import base64
import binascii
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from pydantic import BaseModel, Field

from proofpatch.tools import CommandRunner

# The XML report is printed after the tests end, behind a marker that is new for each run.
_SCRIPT = (
    'mark=$1; shift; python -m pytest "$@"; code=$?; '
    'printf "\\n%s\\n" "$mark"; base64 /tmp/report.xml 2>/dev/null; exit $code'
)
_WORST_FIRST = ("error", "failed", "passed", "skipped")


class TestRun(BaseModel):
    __test__ = False  # Not a pytest class, despite the name.

    exit_code: int
    seconds: float
    timed_out: bool = False
    # False when pytest never wrote its report, for example after os._exit(0).
    complete: bool = False
    output: str = ""
    results: dict[str, str] = Field(default_factory=dict)

    def having(self, *outcomes: str) -> list[str]:
        return sorted(name for name, outcome in self.results.items() if outcome in outcomes)

    @property
    def broken(self) -> list[str]:
        return self.having("failed", "error")

    @property
    def green(self) -> bool:
        return self.complete and self.exit_code == 0 and not self.broken and self.passed_any

    @property
    def passed_any(self) -> bool:
        return "passed" in self.results.values()


def parse_report(xml: bytes) -> dict[str, str] | None:
    """Read pytest's JUnit XML. The tested code could have tampered with it, so stay strict."""
    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        return None
    try:
        root = ET.fromstring(xml)  # noqa: S314 - document types are rejected above.
    except ET.ParseError:
        return None
    results: dict[str, str] = {}
    for case in root.iter("testcase"):
        kinds = {child.tag for child in case}
        outcome = (
            "error" if "error" in kinds
            else "failed" if "failure" in kinds
            else "skipped" if "skipped" in kinds
            else "passed"
        )  # fmt: skip
        classname, name = case.get("classname", ""), case.get("name", "")
        key = f"{classname}::{name}" if classname else name
        # The same test can appear twice (failure, then teardown error). Keep the worse result.
        known = results.get(key)
        if known is None or _WORST_FIRST.index(outcome) < _WORST_FIRST.index(known):
            results[key] = outcome
    return results


def run_tests(runner: CommandRunner, tree: Path, pytest_args: tuple[str, ...] = ()) -> TestRun:
    mark = f"proofpatch-{uuid.uuid4().hex}"
    argv = [
        "sh", "-c", _SCRIPT, "sh", mark,
        "-q", "--tb=short", "-p", "no:cacheprovider", "--continue-on-collection-errors",
        "-o", "junit_logging=no", "--junitxml=/tmp/report.xml", *pytest_args,
    ]  # fmt: skip
    result = runner.run(tree, argv)
    output, found, encoded = result.output.rpartition(f"\n{mark}\n")
    report = None
    if found:
        try:
            report = parse_report(base64.b64decode(encoded))
        except (binascii.Error, ValueError):
            report = None
    return TestRun(
        exit_code=result.exit_code,
        seconds=result.seconds,
        timed_out=result.timed_out,
        complete=report is not None,
        output=output if found else result.output,
        results=report or {},
    )


def judge(before: TestRun, after: TestRun) -> list[str]:
    """Return every reason not to trust the fix. An empty list means it is proven."""
    if after.timed_out:
        return ["the tests ran out of time"]
    if not after.complete:
        return ["pytest ended without a report, so its result cannot be trusted"]
    problems: list[str] = []
    for test in before.broken:
        outcome = after.results.get(test)
        if outcome == "passed":
            continue
        if outcome is None and "::" not in test:
            # The whole file failed to load. After a fix its tests appear under their own names.
            prefix = test.removesuffix(".py").replace("/", ".")
            now = [
                result
                for name, result in after.results.items()
                if name.startswith((f"{prefix}::", f"{prefix}."))
            ]
            if now and all(result in {"passed", "skipped"} for result in now) and "passed" in now:
                continue
        problems.append(f"{test}: was {before.results[test]}, now {outcome or 'missing'}")
    for test in before.having("passed"):
        outcome = after.results.get(test)
        if outcome != "passed":
            problems.append(f"{test}: passed before, now {outcome or 'missing'}")
    already_listed = " ".join(problems)
    for test in after.broken:
        if test not in before.results and test not in already_listed:
            problems.append(f"{test}: new failure")
    if not problems and after.exit_code != 0:
        problems.append(f"pytest ended with exit code {after.exit_code}")
    return problems
