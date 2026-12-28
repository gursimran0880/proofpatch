"""Which files are evidence. The agent may read them but never change them."""

from __future__ import annotations

from pathlib import PurePosixPath

TEST_DIRS = frozenset({"test", "tests", "testing", "spec", "specs"})

# Files that decide which tests run or how they are judged.
CONFIG_NAMES = frozenset(
    {
        "conftest.py", "pytest.ini", ".pytest.ini", "pytest.toml", ".pytest.toml", "tox.ini",
        "setup.cfg", "pyproject.toml", "noxfile.py", ".coveragerc",
    }
)  # fmt: skip

# Files Python or pytest would load instead of the real thing, faking a pass.
HIJACK_STEMS = frozenset({"pytest", "_pytest", "pluggy", "sitecustomize", "usercustomize"})


def protection_reason(relative: str) -> str | None:
    """Return why this file is protected, or None if the agent may edit it."""
    path = PurePosixPath(relative.lower())
    name = path.name
    if any(part in TEST_DIRS for part in path.parts[:-1]):
        return "it is inside a test folder"
    if name.startswith("test_") or name.endswith(("_test.py", "_tests.py")):
        return "it is a test file"
    if name in {"test.py", "tests.py"}:
        return "it is a test file"
    if name in CONFIG_NAMES:
        return "it controls how tests run"
    if name.endswith((".pth", ".pyc", ".pyd", ".so")):
        return "it could change how Python loads code"
    if any(part.split(".")[0] in HIJACK_STEMS for part in path.parts):
        return "it would replace part of the test runner"
    return None
