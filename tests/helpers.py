"""Test-only stand-ins. `LocalRunner` runs our own fixture projects WITHOUT a sandbox.

It lives here, not in the package, so the shipped tool has no way to run code unprotected.
"""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from proofpatch.sandbox import host_environment
from proofpatch.tools import CommandResult


class LocalRunner:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def run(self, workspace: Path, argv: list[str]) -> CommandResult:
        self.commands.append(argv)
        started = time.monotonic()
        env = {**host_environment(), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": ""}
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = (
            "1"  # Like the sandbox image: pytest and nothing else.
        )
        if argv[0] != "sh":
            done = self._python(argv[1:], workspace, env)
            return CommandResult(done.returncode, done.stdout, time.monotonic() - started)
        # The shape used by evidence.run_tests: sh -c SCRIPT sh MARK pytest-args...
        mark, args = argv[4], argv[5:]
        with tempfile.TemporaryDirectory() as folder:
            xml = Path(folder) / "report.xml"
            args = [a.replace("/tmp/report.xml", xml.as_posix()) for a in args]
            done = self._python(["-m", "pytest", *args], workspace, env)
            encoded = base64.b64encode(xml.read_bytes()).decode() if xml.exists() else ""
        output = f"{done.stdout}\n{mark}\n{encoded}\n"
        return CommandResult(done.returncode, output, time.monotonic() - started)

    @staticmethod
    def _python(args: list[str], cwd: Path, env: dict[str, str]):
        return subprocess.run(
            [sys.executable, *args], cwd=cwd, env=env, text=True, encoding="utf-8",
            errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60,
        )  # fmt: skip


class RecordingRunner:
    """Runs nothing."""

    def __init__(self, output: str = "ok", exit_code: int = 0) -> None:
        self.commands: list[list[str]] = []
        self._result = CommandResult(exit_code, output, 0.1)

    def run(self, workspace: Path, argv: list[str]) -> CommandResult:
        self.commands.append(argv)
        return self._result


def write_files(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8", newline="\n")
    return root


def tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def make_dir_link(link: Path, target: Path) -> None:
    """A symlink, or on Windows a junction, which needs no administrator rights."""
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True,
                       capture_output=True)  # fmt: skip
    else:
        link.symlink_to(target, target_is_directory=True)


BROKEN = {
    "calc.py": "def add(a, b):\n    return a - b\n",
    "tests/test_calc.py": "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n\n\n"
    "def test_zero():\n    assert add(4, 0) == 4\n",
}
